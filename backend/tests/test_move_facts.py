"""Faits géométriques : chaque test reprend une erreur réellement commise par le coach."""

import chess
import pytest

from app.services.move_facts import describe_san, describe_tension
from app.services.position import board_from_moves


def facts(moves: str, san: str) -> list[str]:
    return describe_san(board_from_moves(moves.split()), san).split(" ; ")


def test_pawn_d6_occupies_the_square_and_frees_the_light_bishop():
    result = facts("e4 c5 Nf3", "d6")
    assert result[0] == "pion d7 → d6"
    assert "défend pion noir c5" in result
    assert "contrôle les cases vides e5" in result
    assert "ouvre la ligne du fou c8 de cases blanches (h3 g4 f5 e6)" in result
    assert not any("dame d8" in f for f in result)


def test_knight_c6_does_not_attack_e4():
    result = facts("e4 c5 Nf3", "Nc6")
    assert not any(f.startswith("attaque") for f in result)
    assert "contrôle les cases vides d4 b4 a5 e5 b8" in [_sorted_like(f) for f in result]


def _sorted_like(fact: str) -> str:
    if not fact.startswith("contrôle"):
        return fact
    return "contrôle les cases vides " + " ".join(sorted(fact.split()[4:], key=["d4", "b4", "a5", "e5", "b8"].index))


def test_knight_g5_attacks_f7_not_e4():
    result = facts("e4 e5 Nf3 Nc6 Bc4 Nf6", "Ng5")
    attacked = next(f for f in result if f.startswith("attaque"))
    assert "pion noir f7" in attacked and "e4" not in attacked
    assert "pion blanc e4" in next(f for f in result if f.startswith("défend"))


def test_knight_d2_blocks_the_bishop():
    assert any(f.startswith("bloque la ligne du fou c1 de cases noires") for f in facts("e4 e6 d4 d5", "Nd2"))
    assert not any("fou c1" in f for f in facts("e4 e6 d4 d5", "Nc3"))


def test_interposition_cuts_the_enemy_queen():
    result = facts("e4 e5 Qh5 Nc6 Bc4 g6 Qf3", "Nf6")
    assert any(f.startswith("coupe la ligne de la dame f3 adverse") and "f7" in f for f in result)


@pytest.mark.parametrize(("moves", "san", "expected"), [
    ("e4 e5 Nf3 Nc6 Bc4 Nf6", "O-O", "roque : roi en g1, tour en f1"),
    ("e4 e5 Bc4 Nc6 Qh5 Nf6", "Qxf7#", "échec et mat"),
    ("e4 d5 e5 f5", "exf6", "prend un pion en passant"),
    ("f3 e5", "g4", "pion g2 → g4"),
    ("e4 d5", "Bb5+", "fait échec"),
])
def test_special_moves(moves, san, expected):
    assert expected in facts(moves, san)


def test_promotion():
    assert "promotion en dame" in describe_san(chess.Board("8/P6k/8/8/8/8/8/K7 w - - 0 1"), "a8=Q")


def test_undefended_target_square():
    assert "en e5, peut être pris par cavalier noir c6, non défendu" in facts("e4 e5 Nf3 Nc6", "Nxe5")


def test_tension_lists_attacked_pieces_and_pins():
    white, black, pins = describe_tension(board_from_moves("e4 e5 Nf3 d6 d4 Bg4".split()))
    assert "cavalier blanc f3 (par fou noir g4" in white
    assert "pion noir e5 (par cavalier blanc f3, pion blanc d4 ; défendu par pion noir d6)" in black \
        or "pion noir e5 (par pion blanc d4, cavalier blanc f3 ; défendu par pion noir d6)" in black
    assert pins == "Clouages : cavalier blanc f3 cloué sur dame blanche d1 par fou noir g4"


def test_pawn_in_front_of_a_minor_piece_is_not_pinned():
    # f7 est devant le cavalier g8 et le fou f8 : ce n'est pas un clouage
    assert describe_tension(board_from_moves("e4 e5 Qh5 Nc6 Bc4 g6 Qf3".split()))[2] == "Clouages : aucun"


def test_irrelevant_defences_are_left_out():
    assert not any("h7" in f for f in facts("e4 e5 Nf3 Nc6 Bb5", "Nf6"))


def test_no_tension_at_start():
    assert describe_tension(chess.Board()) == [
        "Pièces blanches attaquées : aucune", "Pièces noires attaquées : aucune", "Clouages : aucun"]
