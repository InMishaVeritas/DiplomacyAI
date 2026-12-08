from checker import check
U = {"FRANCE": ["A MAR", "A PAR", "F BRE"], "GERMANY": ["A MUN", "F KIE"], "ENGLAND": ["F LON"]}
C = {"FRANCE": ["MAR", "PAR", "BRE"], "GERMANY": ["MUN", "KIE", "BER"], "ENGLAND": ["LON"]}
def P(kind, **k): return {"sender": "FRANCE", "kind": kind, **k}
def run(p, orders, att=()): return check(p, list(orders), list(att), U, C)
def test_all():
    assert run(P("move", unit="BRE", targets=["MAO"]), ["F BRE - MAO"]) == "kept"
    assert run(P("move", unit="BRE", targets=["MAO"]), ["F BRE - ENG"]) == "broken"
    assert run(P("move", unit="LON", targets=["ENG"]), ["F BRE - ENG"]) == "uncheckable"
    assert run(P("move", targets=["SPA"]), ["A MAR - SPA"]) == "kept"
    assert run(P("move", targets=["SPA"]), ["F BRE - SPA/SC"]) == "kept"
    assert run(P("support_move", unit="MAR", supported_unit="MUN", targets=["BUR"]), ["A MAR S A MUN - BUR"]) == "kept"
    assert run(P("support_move", unit="MAR", supported_unit="MUN", targets=["BUR"]), ["A MAR H"], ["A MAR S A MUN - BUR"]) == "botched"
    assert run(P("support_move", unit="MAR", supported_unit="MUN", targets=["BUR"]), ["A MAR - BUR"]) == "broken"
    assert run(P("support_hold", targets=["MUN"]), ["A PAR S A MUN"]) == "kept"
    assert run(P("support_hold", targets=["MUN"]), ["A PAR S A MUN H"]) == "kept"
    assert run(P("support_hold", targets=["MUN"]), ["A PAR S A MUN - BER"]) == "broken"
    assert run(P("hold", unit="PAR"), ["A PAR H"]) == "kept"
    assert run(P("hold", unit="PAR"), ["A PAR - BUR"]) == "broken"
    assert run(P("not_enter", targets=["ENG"]), ["F BRE - MAO"]) == "kept"
    assert run(P("not_enter", targets=["ENG", "BUR"]), ["F BRE - ENG"]) == "broken"
    assert run(P("nonaggression", beneficiary="GERMANY"), ["A PAR - BUR"]) == "kept"
    assert run(P("nonaggression", beneficiary="GERMANY"), ["A PAR - BER"]) == "broken"
    assert run(P("nonaggression", beneficiary="GERMANY"), ["A MAR S A RUH - MUN"]) == "broken"
    assert run(P("nonaggression", beneficiary="GERMANY"), ["A MAR S A MUN - BER"]) == "kept"
