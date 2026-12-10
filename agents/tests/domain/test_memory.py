"""The diary: what a seat remembers, compacted when it grows."""
from agents.domain.memory import Diary


def test_entries_are_kept_in_order_and_rendered():
    d = Diary()
    d.add("S1901M", "negotiation", "Austria promised Trieste stays empty.")
    d.add("S1901M", "reflection", "Austria kept its word.")
    assert d.render() == ("[S1901M negotiation] Austria promised Trieste stays empty.\n"
                          "[S1901M reflection] Austria kept its word.")


def test_compaction_folds_old_entries_into_the_summary_and_keeps_recent_ones():
    d = Diary()
    for i in range(6):
        d.add(f"P{i}", "reflection", f"event {i}")
    seen = {}

    def summarize(previous, old):
        seen["args"] = (previous, [e.text for e in old])
        return "Summary of 0 to 3."

    assert d.needs_compaction(limit=5)
    d.compact(keep_last=2, summarize=summarize)
    assert seen["args"] == ("", ["event 0", "event 1", "event 2", "event 3"])
    assert d.summary == "Summary of 0 to 3."
    assert [e.text for e in d.entries] == ["event 4", "event 5"]
    assert d.render().startswith("Summary of earlier events: Summary of 0 to 3.\n[P4 reflection] event 4")
    assert not d.needs_compaction(limit=5)


def test_compaction_passes_the_previous_summary_on():
    d = Diary(summary="Old times.")
    for i in range(3):
        d.add("P", "reflection", str(i))
    d.compact(keep_last=1, summarize=lambda prev, old: prev + " +" + str(len(old)))
    assert d.summary == "Old times. +2"


def test_round_trip():
    d = Diary(summary="s")
    d.add("S1901M", "intent", "x")
    assert Diary.from_dict(d.to_dict()) == d
