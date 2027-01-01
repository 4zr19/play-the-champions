from styleengine.overlap import same_game, similar_names


def test_similar_names():
    assert similar_names("suravlev", "zuravlev") and similar_names("malicikov", "malsikov") and similar_names("dvoretski", "dvorezki")
    assert not similar_names("klaric", "spaski") and not similar_names("", "tal")


def test_same_game_rules():
    assert same_game(39, 1.0, True, True, False, True)
    assert same_game(38, 1.0, False, True, False, True)          # wrong opponent in one source
    assert not same_game(12, .4, False, True, False, True)       # a shared opening line
    assert not same_game(30, 1.0, True, True, True, False)       # exact dates far apart
