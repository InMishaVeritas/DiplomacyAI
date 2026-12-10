"""Who may read or act as which seat. Pure."""
import pytest

from api.domain.rights import Forbidden, Principal, read_seat, require_admin, require_observer, write_seat

SEAT = Principal(role="seat", game_id="g1", seat="MILAN")
OBS = Principal(role="observer", game_id="g1")
ADMIN = Principal(role="admin")


def test_a_seat_reads_only_itself():
    assert read_seat(SEAT, "g1", None) == "MILAN"
    assert read_seat(SEAT, "g1", "MILAN") == "MILAN"
    with pytest.raises(Forbidden):
        read_seat(SEAT, "g1", "VIENNA")


def test_keys_belong_to_one_game():
    with pytest.raises(Forbidden):
        read_seat(SEAT, "g2", None)
    with pytest.raises(Forbidden):
        read_seat(OBS, "g2", "MILAN")


def test_an_observer_reads_any_seat_or_all():
    assert read_seat(OBS, "g1", "VIENNA") == "VIENNA"
    assert read_seat(OBS, "g1", None) is None


def test_only_a_seat_acts_and_only_as_itself():
    assert write_seat(SEAT, "g1") == "MILAN"
    for p in (OBS, ADMIN):
        with pytest.raises(Forbidden):
            write_seat(p, "g1")


def test_admin_and_observer_checks():
    require_admin(ADMIN)
    with pytest.raises(Forbidden):
        require_admin(OBS)
    require_observer(OBS, "g1")
    require_observer(ADMIN, "g1")
    with pytest.raises(Forbidden):
        require_observer(SEAT, "g1")
