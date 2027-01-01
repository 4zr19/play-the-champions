from styleengine.extract import parse_text


def test_illegal_move_is_flagged_and_legal_part_kept():
    r = parse_text('[Event "x"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 Ke5 4. O-O *\n')
    assert r["parse_error"] and r["plies"] == 5


def test_comments_variations_and_nags_are_ignored():
    r = parse_text('[Event "x"]\n\n1. e4 $1 {best} e5 (1... c5 2. Nf3) 2. Nf3 *\n')
    assert r["moves"] == "e2e4 e7e5 g1f3" and not r["parse_error"]


def test_castling_en_passant_promotion_and_setup():
    r = parse_text('[Event "x"]\n\n1. e4 a6 2. e5 d5 3. exd6 a5 4. dxc7 a4 5. cxb8=Q Rxb8 6. Nf3 a3 7. Be2 axb2 8. O-O bxa1=N *\n')
    assert "e5d6" in r["moves"] and "c7b8q" in r["moves"] and "e1g1" in r["moves"] and r["moves"].endswith("b2a1n")
    assert parse_text('[Event "x"]\n[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"]\n\n1. e4 *\n')["nonstandard"]
