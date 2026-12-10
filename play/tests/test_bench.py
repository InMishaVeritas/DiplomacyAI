"""The benchmark's scoring and cases: a wrong scorer would crown the wrong model."""
from play.bench import compare, personas, places, report, summary
from play.bench_cases import EAR, VOICE

PEACE = [{"by": "ITALY", "type": "non_aggression", "toward": "FRANCE"}, {"by": "FRANCE", "type": "keep_out", "provinces": ["PIE", "TYR"]}]


def test_term_sets_match_whatever_the_order():
    got = {"terms": [{"by": "FRANCE", "type": "keep_out", "provinces": ["TYR", "PIE"]}, PEACE[0]]}
    assert compare(PEACE, got) == {"exact": True, "hit": 2, "gold": 2, "got": 2}


def test_a_missing_or_extra_term_is_not_exact():
    assert compare(PEACE, {"terms": PEACE[:1]}) == {"exact": False, "hit": 1, "gold": 2, "got": 1}
    extra = {"terms": PEACE + [{"by": "ITALY", "type": "hold", "unit": "VEN"}]}
    assert compare(PEACE, extra)["exact"] is False and compare(PEACE, extra)["got"] == 3


def test_nothing_proposed_matches_none():
    assert compare(None, None)["exact"] is True
    assert compare(None, {"terms": PEACE})["exact"] is False


def test_every_case_names_real_seats_and_places():
    where = places()
    seats = {"AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"}
    terms = [t for *_, gold in EAR for t in gold or []] + [t for *_, c in VOICE for t in c.get("terms", [])]
    for t in terms:
        assert t["by"] in seats and t.get("toward", "ITALY") in seats and t.get("against", "ITALY") in seats
        assert all(t.get(f, "VEN") in where for f in ("unit", "target", "supported")), t
        assert all(p in where for p in t.get("provinces", [])), t
    for name, sender, me, *_ in EAR:
        assert sender in seats and me in seats and sender != me, name


def test_the_voice_personas_hold_no_secret_ambition():
    for seat, text in personas().items():
        assert "# Your character" in text and "secret" not in text.lower(), seat


def test_the_report_tabulates_every_model():
    ear = [{"case": c[0], "s": 1.0, "read": None, "error": None, "exact": True, "hit": 0, "gold": 0, "got": 0} for c in EAR]
    voice = [{"case": "A→B proposal", "s": 2.0, "chars": 100, "gist": "g", "letter": "L", "back": None, "error": None,
              "exact": False, "hit": 1, "gold": 2, "got": 1}]
    rows = [{"model": "m1", "ear": ear, "voice": voice}, {"model": "m2", "ear": ear, "voice": voice}]
    assert summary(rows[0])["ear exact"] == f"{len(EAR)}/{len(EAR)}" and summary(rows[0])["voice round trip"] == "0/1"
    text = report(rows)
    assert "| m1 |" in text and "| m2 |" in text and "✗ 1/2 (+0)" in text
