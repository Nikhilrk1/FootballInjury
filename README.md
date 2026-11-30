# Fieldhouse Waiver Wire

A small, browser-only fantasy football waiver-wire dashboard concept. It includes a position-filtered player pool, search, risk and trend sorting, a local watchlist, and a 7/14-day view-interest comparison.

## Run

Open `index.html` directly in a browser. The app has no build step or external dependencies.

## Data and model boundary

`app.js` contains sample players, illustrative injury-likelihood percentages, and mock player-view counts. Nothing is connected to a live model, analytics source, or NFL data feed. The trend baseline is represented as an equivalent prior-period average. Replace the sample data and connect the separately developed model before using this for real decisions. Injury likelihoods are not medical advice.

## Main files

- `index.html` contains the page structure and accessible controls.
- `styles.css` contains the responsive layout and visual system.
- `app.js` contains demo data, filtering, sorting, trend calculations, and watchlist behavior.
