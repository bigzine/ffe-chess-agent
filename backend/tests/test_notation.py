from app.services.notation import clean_llm_text, to_french


def test_to_french_pieces_and_promotion():
    assert to_french("4...Qg5 5.Bxf7+ Kd8 6.O-O Qxe5") == "4...Dg5 5.Fxf7+ Rd8 6.O-O Dxe5"
    assert to_french("Nbd7 Rae1 exd8=Q+ e4 O-O-O") == "Cbd7 Tae1 exd8=D+ e4 O-O-O"
    assert to_french("e4") == "e4"


def test_cyrillic_lookalikes_are_replaced():
    assert clean_llm_text("7.Db3 Dе7 8.d3 Cе6") == "7.Db3 De7 8.d3 Ce6"
