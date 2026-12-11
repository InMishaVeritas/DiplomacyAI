from court.domain.calendar import season


def test_a_phase_reads_as_season_and_year():
    assert season("S1901M") == "Spring 1901"
    assert season("F1903M") == "Autumn 1903"
    assert season("F1903R") == "Autumn 1903 (retreats)"
    assert season("W1905A") == "Winter 1905 (builds)"


def test_anything_else_is_left_as_it_is():
    assert season("this season") == "this season"
    assert season("") == ""
