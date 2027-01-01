from styleengine.clean import agree_on_players


def r(w, b, src, ev="Candidates Tournament", d="1959.10.21", ws=None, bs=None):
    return dict(w_key=w, b_key=b, w_target=w if ws else None, b_target=b if bs else None, w_status=ws, b_status=bs, Source=src, Event=ev, Date=d)


def test_misattributed_opponent_loses_the_vote():
    g = [r("smislov", "petrosian", "Legacy Software Dump"), r("smislov", "tal", "Historical Archive", "Unknown", "1959.??.??", bs="accept")]
    kept, clash = agree_on_players(g)
    assert clash and [k["b_key"] for k in kept] == ["petrosian"]


def test_spelling_variants_are_not_a_dispute():
    g = [r("tal", "korcnoi", "PGNMentor/Tal", ws="accept"), r("tal", "kortsnoi", "Historical Archive", ws="ambiguous")]
    kept, clash = agree_on_players(g)
    assert not clash and len(kept) == 2
