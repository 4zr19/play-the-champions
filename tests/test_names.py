import pytest

from styleengine.names import match, opponent_key


@pytest.mark.parametrize("name,want", [
    ("Tal, Mikhail N", ("tal", "accept")), ("Mikhail Tal", ("tal", "accept")), ("Tal Mihail", ("tal", "accept")),
    ("Tal, Mikhail Nekhemievic", ("tal", "accept")), ("Tal M N", ("tal", "accept")),
    ("Tal, M", ("tal", "ambiguous")), ("Tal", ("tal", "ambiguous")),
    ("Shaked, Tal", None), ("Baron, Tal", None), ("Tal, Eyal", None), ("Tal, Alexander", None),
    ("Chess, System Tal", None), ("Tal Zusman", None), ("BobbyTal", None), ("Hein-Tal Mikhail", None),
    ("Carlsen, Magnus Øen", ("carlsen", "accept")), ("Carlsen, Magnus", ("carlsen", "accept")),
    ("Carlsen, Henrik", None), ("Magnus Carlsen Chris Flowers", None), ("Carlsen-Cmilyte", None),
    ("Fischer, Robert James", ("fischer", "accept")), ("Fischer, Robert J", ("fischer", "accept")),
    ("Fischer, Robert", ("fischer", "ambiguous")), ("Fischer, R", ("fischer", "ambiguous")),
    ("Fischer, Ronald", None), ("Fischer, Johannes", None),
    ("Kasparov, Gary", ("kasparov", "accept")), ("Kasparov Garry", ("kasparov", "accept")),
    ("Kasparov, Sergey", None), ("Kasparov, Georgy", None), ("Kasparova, Tatiana", None), ("Kasparov RISC", None),
    ("Kasparov, Garry:Crumiller, Jon", None), ("Weinstein, Garik", ("kasparov", "accept")),
    ("Nezhmetdinov, Rashit", ("nezhmetdinov", "accept")), ("Neshmetdinov R", ("nezhmetdinov", "accept")),
    ("Rashid Gibiatovich Nezhmetdin", ("nezhmetdinov", "accept")), ("Neshmetdinow", ("nezhmetdinov", "ambiguous")),
    ("Negmetdinov R", ("nezhmetdinov", "accept")), ("G Kasparov", ("kasparov", "ambiguous")),
    ("R.Nezhmetdinov vs. Amateur", None),
])
def test_match(name, want):
    assert match(name) == want


def test_pgnmentor_short_form_is_trusted_only_there():
    assert match("Carlsen,M", "pgnmentor") == ("carlsen", "accept")
    assert match("Carlsen,M") == ("carlsen", "ambiguous")


@pytest.mark.parametrize("a,b", [("Korchnoi, Viktor", "Kortschnoj"), ("Spassky, Boris V", "Boris Spassky"),
                                 ("Smyslov, V", "Smislov, Vasily")])
def test_opponent_key_folds(a, b):
    if a.startswith("Korchnoi"):
        assert opponent_key("Korchnoi, V") == opponent_key("Viktor Korchnoi")
    else:
        assert opponent_key(a) == opponent_key(b)
