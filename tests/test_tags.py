import pytest

from styleengine.tags import event_kind, is_online, time_class


@pytest.mark.parametrize("event,tag,want", [
    ("World Blitz", "Classical", "blitz"), ("Wch Rapid", None, "rapid"), ("Bled-Zagreb-Belgrade ct", None, "unknown"),
    ("Tata Steel", "Classical", "classical"), ("X", "15+0", "rapid"), ("X", "2700+15", "rapid"), ("X", "240+2", "blitz"),
    ("X", "40/5400+30:1800+30", "classical"), ("X", "40/9000:16/5400:0", "classical"), ("X", "40/100:0", "classical"),
    ("X", "90+30", "classical"), ("X", "60", "bullet"), ("USSR corr", None, "correspondence"),
    ("chess.com Speed 1m+1spm 2017", None, "bullet"), ("Katara Bullet Final 2020", None, "bullet"),
    ("Interzonal", None, "unknown"), ("Tal Memorial", "Classical", "classical"),
])
def test_time_class(event, tag, want):
    assert time_class(event, "", tag) == want


@pytest.mark.parametrize("event,want", [
    ("Simul, 41b", "simul"), ("Clock simul", "simul"), ("Simultaneous", "simul"), ("Melody Amber Blindfold", "blindfold"),
    ("Consultation game", "consultation"), ("Exhibition", "exhibition"), ("Candidates", "normal"),
    ("Simferopol", "normal"), ("Bundesliga 2004", "normal"), ("Tal Memorial 8th", "normal"),
])
def test_event_kind(event, want):
    assert event_kind(event, "") == want


def test_online():
    assert is_online("chess.com SpeedChess 2023", "chess.com INT", 2023)
    assert not is_online("International", "Hastings", 2005)
    assert not is_online("Tata Steel", "Wijk aan Zee", 2020)
    assert not is_online("Internet Cup", "", 1960)
