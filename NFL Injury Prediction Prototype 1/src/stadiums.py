"""Approximate stadium coordinates (lat, lon) keyed by nflverse stadium_id.

Used only for travel distance (predictor #20), so ~1 km precision is plenty.
"""

STADIUM_COORDS = {
    "ATL00": (33.7577, -84.4008),   # Georgia Dome
    "ATL97": (33.7554, -84.4008),   # Mercedes-Benz Stadium
    "BAL00": (39.2780, -76.6227),
    "BOS00": (42.0909, -71.2643),
    "BUF00": (42.7738, -78.7870),
    "BUF01": (43.6414, -79.3894),   # Rogers Centre, Toronto
    "CAR00": (35.2258, -80.8528),
    "CHI98": (41.8623, -87.6167),
    "CIN00": (39.0955, -84.5161),
    "CLE00": (41.5061, -81.6995),
    "DAL00": (32.7473, -97.0945),
    "DEN00": (39.7439, -105.0201),
    "DET00": (42.3400, -83.0456),
    "FRA00": (50.0686, 8.6455),     # Frankfurt
    "GER00": (48.2188, 11.6247),    # Munich
    "GNB00": (44.5013, -88.0622),
    "HOU00": (29.6847, -95.4107),
    "IND00": (39.7601, -86.1639),
    "JAX00": (30.3239, -81.6373),
    "KAN00": (39.0489, -94.4839),
    "LAX01": (33.9535, -118.3392),  # SoFi
    "LAX97": (33.8644, -118.2611),  # StubHub Center
    "LAX99": (34.0141, -118.2879),  # LA Coliseum
    "LON00": (51.5560, -0.2796),    # Wembley
    "LON01": (51.4560, -0.3415),    # Twickenham
    "LON02": (51.6043, -0.0664),    # Tottenham
    "MAD01": (40.4531, -3.6883),    # Bernabeu
    "MEL00": (-37.8200, 144.9834),  # MCG
    "MEX00": (19.3029, -99.1505),   # Azteca
    "MIA00": (25.9580, -80.2389),
    "MIN00": (44.9738, -93.2581),   # Metrodome
    "MIN01": (44.9736, -93.2575),   # U.S. Bank
    "MIN98": (44.9765, -93.2245),   # TCF Bank
    "MUN01": (48.2188, 11.6247),
    "NAS00": (36.1665, -86.7713),
    "NOR00": (29.9511, -90.0812),
    "NYC01": (40.8135, -74.0745),
    "OAK00": (37.7516, -122.2005),
    "PAR00": (48.9244, 2.3601),
    "PHI00": (39.9008, -75.1675),
    "PHO00": (33.5276, -112.2626),
    "PIT00": (40.4468, -80.0158),
    "RIO00": (-22.9121, -43.2302),
    "SAO00": (-23.5453, -46.4742),
    "SDG00": (32.7831, -117.1196),
    "SEA00": (47.5952, -122.3316),
    "SFO00": (37.7136, -122.3862),
    "SFO01": (37.4030, -121.9700),
    "STL00": (38.6328, -90.1885),
    "TAM00": (27.9759, -82.5033),
    "VEG00": (36.0909, -115.1833),
    "WAS00": (38.9076, -76.8645),
}

# A few games are filed under the home team's id but were played abroad.
NAME_OVERRIDES = {
    "Tottenham Hotspur Stadium": "LON02",
    "Tottenham Stadium": "LON02",
}

INTERNATIONAL = {"BUF01", "FRA00", "GER00", "LON00", "LON01", "LON02", "MAD01",
                 "MEL00", "MEX00", "MUN01", "PAR00", "RIO00", "SAO00"}
