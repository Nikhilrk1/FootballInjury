const players = [
  { id: "achane", name: "De'Von Achane", initials: "DA", position: "RB", team: "MIA", risk: 17, views7: 842, base7: 610, views14: 1668, base14: 1220 },
  { id: "london", name: "Drake London", initials: "DL", position: "WR", team: "ATL", risk: 12, views7: 719, base7: 580, views14: 1382, base14: 1160 },
  { id: "mcbride", name: "Trey McBride", initials: "TM", position: "TE", team: "ARI", risk: 9, views7: 668, base7: 440, views14: 1297, base14: 880 },
  { id: "purdy", name: "Brock Purdy", initials: "BP", position: "QB", team: "SF", risk: 21, views7: 558, base7: 510, views14: 1086, base14: 1020 },
  { id: "cook", name: "James Cook", initials: "JC", position: "RB", team: "BUF", risk: 14, views7: 532, base7: 390, views14: 1031, base14: 780 },
  { id: "flowers", name: "Zay Flowers", initials: "ZF", position: "WR", team: "BAL", risk: 19, views7: 491, base7: 520, views14: 964, base14: 1040 },
  { id: "stroud", name: "C.J. Stroud", initials: "CS", position: "QB", team: "HOU", risk: 11, views7: 455, base7: 330, views14: 883, base14: 660 },
  { id: "kincaid", name: "Dalton Kincaid", initials: "DK", position: "TE", team: "BUF", risk: 24, views7: 402, base7: 370, views14: 774, base14: 740 },
  { id: "warren", name: "Jaylen Warren", initials: "JW", position: "RB", team: "PIT", risk: 8, views7: 386, base7: 250, views14: 742, base14: 500 },
  { id: "reed", name: "Jayden Reed", initials: "JR", position: "WR", team: "GB", risk: 27, views7: 354, base7: 410, views14: 692, base14: 820 },
  { id: "mayfield", name: "Baker Mayfield", initials: "BM", position: "QB", team: "TB", risk: 16, views7: 327, base7: 290, views14: 641, base14: 580 },
  { id: "freg", name: "Tucker Kraft", initials: "TK", position: "TE", team: "GB", risk: 7, views7: 298, base7: 195, views14: 567, base14: 390 }
];
const teamCities = { MIA: "Miami", ATL: "Atlanta", ARI: "Arizona", SF: "San Francisco", BUF: "Buffalo", BAL: "Baltimore", HOU: "Houston", PIT: "Pittsburgh", GB: "Green Bay", TB: "Tampa Bay" };

const state = { position: "ALL", period: 14, scope: "all", sort: "trending", query: "", watchlist: new Set() };
const rows = document.querySelector("#player-rows");
const emptyState = document.querySelector("#empty-state");
const searchInput = document.querySelector("#player-search");
const numberFormat = new Intl.NumberFormat("en-US");

function getMetrics(player) {
  const views = player[`views${state.period}`];
  const baseline = player[`base${state.period}`];
  return { views, baseline, delta: Math.round(((views - baseline) / baseline) * 100) };
}

function riskBand(risk) {
  if (risk >= 25) return "high";
  if (risk >= 15) return "medium";
  return "low";
}

function filteredPlayers() {
  const query = state.query.trim().toLowerCase();
  const result = players.filter((player) => {
    const matchesPosition = state.position === "ALL" || player.position === state.position;
    const matchesQuery = !query || [player.name, player.team, teamCities[player.team], player.position].some((value) => value.toLowerCase().includes(query));
    const matchesScope = state.scope === "all" || state.watchlist.has(player.id);
    const matchesTrend = !document.querySelector("#trending-only")?.checked || getMetrics(player).delta > 0;
    return matchesPosition && matchesQuery && matchesScope && matchesTrend;
  });

  const sorters = {
    trending: (a, b) => getMetrics(b).delta - getMetrics(a).delta,
    "risk-high": (a, b) => b.risk - a.risk,
    "risk-low": (a, b) => a.risk - b.risk,
    views: (a, b) => getMetrics(b).views - getMetrics(a).views,
    name: (a, b) => a.name.localeCompare(b.name)
  };
  return result.sort(sorters[state.sort]);
}

function renderRows() {
  const shown = filteredPlayers();
  rows.innerHTML = shown.map((player) => {
    const { views, delta } = getMetrics(player);
    const band = riskBand(player.risk);
    const trendClass = delta > 0 ? "up" : delta < 0 ? "down" : "";
    const arrow = delta > 0 ? "↑" : delta < 0 ? "↓" : "–";
    const saved = state.watchlist.has(player.id);
    return `<tr>
      <td><div class="player-cell"><span class="player-initials" aria-hidden="true">${player.initials}</span><div><div class="player-name">${player.name}</div><div class="player-meta">Sample player profile</div></div></div></td>
      <td><span class="position-tag">${player.position}</span><span class="team-name">${player.team}</span></td>
      <td><div class="risk-cell"><span class="risk-value ${band}">${player.risk}%</span><span class="risk-track" aria-hidden="true"><span class="risk-fill ${band}" style="display:block;width:${player.risk * 2}%"></span></span></div></td>
      <td><span class="views-value">${numberFormat.format(views)}</span><span class="views-label">views / ${state.period} days</span></td>
      <td><span class="trend-value ${trendClass}"><span class="arrow" aria-hidden="true">${arrow}</span>${delta > 0 ? "+" : ""}${delta}%</span></td>
      <td><button class="star-button${saved ? " saved" : ""}" type="button" data-save="${player.id}" aria-label="${saved ? "Remove" : "Add"} ${player.name} ${saved ? "from" : "to"} watchlist" aria-pressed="${saved}">${saved ? "★" : "☆"}</button></td>
    </tr>`;
  }).join("");
  emptyState.hidden = shown.length > 0;
  document.querySelector("#result-count").textContent = `${shown.length} player${shown.length === 1 ? "" : "s"}`;
  document.querySelector("#watchlist-count").textContent = state.watchlist.size;
  rows.querySelectorAll("[data-save]").forEach((button) => {
    button.addEventListener("click", () => {
      const id = button.dataset.save;
      if (state.watchlist.has(id)) state.watchlist.delete(id);
      else state.watchlist.add(id);
      render();
    });
  });
}

function renderTrending() {
  const trending = players
    .map((player) => ({ player, ...getMetrics(player) }))
    .filter((entry) => entry.delta > 0)
    .sort((a, b) => b.delta - a.delta)
    .slice(0, 4);
  const maxDelta = Math.max(...trending.map((entry) => entry.delta), 1);
  document.querySelector("#trending-list").innerHTML = trending.map(({ player, views, delta }, index) => `
    <li class="trend-card">
      <div class="trend-card-top"><span class="trend-rank">0${index + 1}</span><span class="trend-value">↑ +${delta}%</span></div>
      <div class="trend-player">${player.name}</div>
      <div class="trend-team">${player.position} · ${player.team} <span> / </span> ${numberFormat.format(views)} views</div>
      <div class="trend-bar" aria-hidden="true"><span style="width:${Math.max(14, delta / maxDelta * 100)}%"></span></div>
    </li>`).join("");
  document.querySelector("#trending-count").textContent = players.filter((player) => getMetrics(player).delta > 0).length;
  document.querySelectorAll(".trending-period").forEach((label) => label.textContent = `${state.period}D`);
  document.querySelector("#views-period-label").textContent = `${state.period}D`;
}

function renderSummary() {
  document.querySelector("#players-count").textContent = players.length;
  const average = Math.round(players.reduce((sum, player) => sum + player.risk, 0) / players.length);
  document.querySelector("#average-risk").textContent = `${average}%`;
}

function render() {
  renderSummary();
  renderTrending();
  renderRows();
}

document.querySelectorAll("[data-position]").forEach((button) => {
  button.addEventListener("click", () => {
    state.position = button.dataset.position;
    document.querySelectorAll("[data-position]").forEach((chip) => {
      const selected = chip === button;
      chip.classList.toggle("selected", selected);
      chip.setAttribute("aria-pressed", selected);
    });
    renderRows();
  });
});

document.querySelectorAll("[data-period]").forEach((button) => {
  button.addEventListener("click", () => {
    state.period = Number(button.dataset.period);
    document.querySelectorAll("[data-period]").forEach((periodButton) => {
      const selected = periodButton === button;
      periodButton.classList.toggle("selected", selected);
      periodButton.setAttribute("aria-pressed", selected);
    });
    render();
  });
});

document.querySelectorAll("[data-scope]").forEach((button) => {
  button.addEventListener("click", () => {
    state.scope = button.dataset.scope;
    document.querySelectorAll("[data-scope]").forEach((scopeButton) => {
      const selected = scopeButton === button;
      scopeButton.classList.toggle("selected", selected);
      scopeButton.setAttribute("aria-pressed", selected);
    });
    renderRows();
  });
});

searchInput.addEventListener("input", (event) => {
  state.query = event.target.value;
  renderRows();
});
document.querySelector("#sort-select").addEventListener("change", (event) => {
  state.sort = event.target.value;
  renderRows();
});
render();
