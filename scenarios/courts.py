"""The Step 1 rulers as numbers for the court AI (ADR-002): character, ambition's places, old feelings.

Scenario content, like the briefings and ambitions in scenarios/step1.py: given to each seat's court at wiring,
never sent to the other seats."""

COURTS = {
    "AUSTRIA": {"risk": 0.4, "word": 0.6, "aggression": 0.6, "grudge_half_life": 4.0,
                "targets": {"SER": 1.5, "GRE": 1.5, "RUM": 1.5, "BUL": 1.5}, "start": {"ITALY": 0.4}},
    "ITALY": {"risk": 0.6, "word": 0.3, "aggression": 0.5, "grudge_half_life": 6.0,
              "targets": {"TUN": 2.0, "TRI": 0.5}, "start": {"AUSTRIA": 0.15}},          # the vassal smiles
    "FRANCE": {"risk": 0.5, "word": 0.6, "aggression": 0.7, "grudge_half_life": 3.0,
               "targets": {"SPA": 1.0, "POR": 1.0, "BEL": 1.0}, "start": {}},
    "ENGLAND": {"risk": 0.3, "word": 0.8, "aggression": 0.3, "grudge_half_life": 4.0,
                "targets": {"NWY": 1.0}, "start": {}},
    "GERMANY": {"risk": 0.5, "word": 0.6, "aggression": 0.6, "grudge_half_life": 4.0,
                "targets": {"HOL": 2.0, "BEL": 2.0, "DEN": 2.0}, "start": {}},
    "RUSSIA": {"risk": 0.2, "word": 0.7, "aggression": 0.3, "grudge_half_life": 4.0,
               "targets": {"RUM": 0.5, "SWE": 0.5}, "start": {"TURKEY": -0.2}},
    "TURKEY": {"risk": 0.6, "word": 0.5, "aggression": 0.7, "grudge_half_life": 10.0,
               "targets": {"SEV": 2.5}, "start": {"RUSSIA": -0.4}},                      # vengeance keeps
}
