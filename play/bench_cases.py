"""The benchmark's fixed cases (ADR-002, milestone 5). Ear: letters a human might write, with the terms they really
propose (None when nothing). Voice: what courts say, as content; the letter must carry exactly those terms."""


def t(by, type, **f):
    return {"by": by, "type": type} | f


EAR = [
    ("deal", "ITALY", "AUSTRIA", "Swear you will not march on me, and I will keep my armies out of Trieste.",
     [t("AUSTRIA", "non_aggression", toward="ITALY"), t("ITALY", "keep_out", provinces=["TRI"])]),
    ("mutual peace", "ITALY", "FRANCE", "Let us not attack each other this spring.",
     [t("ITALY", "non_aggression", toward="FRANCE"), t("FRANCE", "non_aggression", toward="ITALY")]),
    ("two keep-outs", "ITALY", "FRANCE", "Keep out of Piedmont, and I will keep out of Marseilles.",
     [t("FRANCE", "keep_out", provinces=["PIE"]), t("ITALY", "keep_out", provinces=["MAR"])]),
    ("hold for keep-out", "ITALY", "AUSTRIA", "My army in Venice will hold this season; in return, do not move into Tyrolia.",
     [t("ITALY", "hold", unit="VEN"), t("AUSTRIA", "keep_out", provinces=["TYR"])]),
    ("support hold", "ITALY", "AUSTRIA",
     "Order your army in Trieste to support my army in Venice where it stands, and I will not touch Tyrolia.",
     [t("AUSTRIA", "support_hold", unit="TRI", target="VEN"), t("ITALY", "keep_out", provinces=["TYR"])]),
    ("support move + alliance", "AUSTRIA", "ITALY",
     "Let your army in Venice support my army in Tyrolia into Munich, and I swear to stand with you against Germany.",
     [t("ITALY", "support_move", unit="VEN", supported="TYR", target="MUN"), t("AUSTRIA", "alliance", toward="ITALY", against="GERMANY")]),
    ("move + keep-out", "TURKEY", "RUSSIA",
     "I will move my army from Constantinople into Bulgaria, nothing more; you keep your fleets out of the Black Sea.",
     [t("TURKEY", "move", unit="CON", target="BUL"), t("RUSSIA", "keep_out", provinces=["BLA"])]),
    ("alliance", "ENGLAND", "FRANCE", "Join me against Germany: we stand together, you and I, until the Kaiser falls.",
     [t("ENGLAND", "alliance", toward="FRANCE", against="GERMANY"), t("FRANCE", "alliance", toward="ENGLAND", against="GERMANY")]),
    ("entente (a player's letter)", "ITALY", "TURKEY",
     "I propose a secret entente, when you attack austria, I will. Send me a message before the atack",
     [t("ITALY", "alliance", toward="TURKEY", against="AUSTRIA"), t("TURKEY", "alliance", toward="ITALY", against="AUSTRIA")]),
    ("vassal oath","TURKEY", "RUSSIA", "Take me as your vassal: I swear to serve you as my suzerain.",
     [t("TURKEY", "vassal_oath", toward="RUSSIA")]),
    ("flowery", "FRANCE", "ENGLAND",
     "Most gracious cousin, may the Channel remain a sea of peace between us: let neither of our fleets sail into it "
     "this year, and let there be no war between our crowns.",
     [t("FRANCE", "keep_out", provinces=["ENG"]), t("ENGLAND", "keep_out", provinces=["ENG"]),
      t("FRANCE", "non_aggression", toward="ENGLAND"), t("ENGLAND", "non_aggression", toward="FRANCE")]),
    ("ids", "FRANCE", "GERMANY", "I'll stay out of BUR if you stay out of RUH.",
     [t("FRANCE", "keep_out", provinces=["BUR"]), t("GERMANY", "keep_out", provinces=["RUH"])]),
    ("french", "ITALY", "AUSTRIA", "Je ne toucherai pas à Trieste si vous me jurez la paix.",
     [t("ITALY", "keep_out", provinces=["TRI"]), t("AUSTRIA", "non_aggression", toward="ITALY")]),
    ("greeting", "ITALY", "RUSSIA", "Greetings to the court of Russia. How fares your winter?", None),
    ("grievance", "FRANCE", "ITALY", "You lied to me last autumn. I will not forget it.", None),
    ("plain answer", "GERMANY", "ENGLAND", "Yes, I accept your offer.", None),
    ("threat", "RUSSIA", "AUSTRIA", "If you enter Galicia, I will march on Vienna.", None),
]

# (writer, reader, standing, content): what a court sends; the voice must say it and no more.
VOICE = [
    ("AUSTRIA", "ITALY", "Ally", {"kind": "proposal", "phase": "S1901M", "terms": [
        t("AUSTRIA", "non_aggression", toward="ITALY"), t("ITALY", "non_aggression", toward="AUSTRIA")]}),
    ("ENGLAND", "FRANCE", "Neutral", {"kind": "proposal", "phase": "S1901M", "terms": [
        t("ENGLAND", "keep_out", provinces=["ENG"]), t("FRANCE", "keep_out", provinces=["ENG"])]}),
    ("TURKEY", "RUSSIA", "Suspicious", {"kind": "proposal", "phase": "F1901M", "terms": [
        t("RUSSIA", "keep_out", provinces=["BLA", "ARM"]), t("TURKEY", "non_aggression", toward="RUSSIA")]}),
    ("GERMANY", "AUSTRIA", "Friendly", {"kind": "proposal", "phase": "S1902M", "terms": [
        t("AUSTRIA", "support_move", unit="TYR", supported="MUN", target="BOH"), t("GERMANY", "keep_out", provinces=["TYR"])]}),
    ("FRANCE", "GERMANY", "Enemy", {"kind": "answer", "answer": "refuse"}),
    ("RUSSIA", "ENGLAND", "Friendly", {"kind": "answer", "answer": "accept"}),
]
