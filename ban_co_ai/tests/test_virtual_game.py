import chess
import pytest
from ai import Engine
from virtual_game import VirtualGame


def play(game, source, target):
    game.click_square(chess.parse_square(source))
    return game.click_square(chess.parse_square(target))


def test_mouse_move_and_automatic_ai_reply(tmp_path):
    game = VirtualGame(state_path=tmp_path / "virtual.json")
    game.tick(0)
    assert game.synced and game.connected
    assert not play(game, "e2", "e5")
    assert not game.board.move_stack
    assert game.click_square(chess.E4)
    assert not play(game, "d2", "d4")
    # [KLTN-18] Gọi Engine.search() trong kiểm thử để mô phỏng AI đáp lại nước đi trên bàn ảo.
    result = Engine(.05).search(game.board.copy(stack=True), 2)
    game.set_ai(result.move)
    assert len(game.board.move_stack) == 2
    assert game.board.turn == game.human_color
    assert game.pending_ai is None
    restored = VirtualGame.load(game.state_path)
    restored.tick(0)
    assert restored.board.fen() == game.board.fen()
    assert restored.synced


@pytest.mark.parametrize("fen,source,target,expected", [
    ("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e4", "d5", "e4d5"),
    ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1", "g1", "e1g1"),
    ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5", "d6", "e5d6"),
])
def test_special_moves(fen, source, target, expected):
    game = VirtualGame(board=chess.Board(fen))
    assert play(game, source, target)
    assert game.board.peek().uci() == expected
    assert game.board.is_valid()


@pytest.mark.parametrize("piece", [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT])
def test_mouse_promotion(piece):
    game = VirtualGame(board=chess.Board("7k/P7/8/8/8/8/8/7K w - - 0 1"))
    game.promote_to = piece
    assert play(game, "a7", "a8")
    assert game.board.piece_type_at(chess.A8) == piece


def test_selection_and_check_restrictions():
    game = VirtualGame(board=chess.Board("4r1k1/8/8/8/8/8/P7/4K3 w - - 0 1"))
    assert not play(game, "a2", "a3")
    assert game.selected_square == chess.A2
    game.click_square(chess.A2)
    assert game.selected_square is None
    assert play(game, "e1", "d1")


def test_restore_pending_ai_and_black_player(tmp_path):
    path = tmp_path / "pending.json"
    game = VirtualGame(human_color=chess.BLACK, state_path=path)
    assert not play(game, "e2", "e4")
    game.pending_ai = chess.Move.from_uci("e2e4")
    game.save()
    restored = VirtualGame.load(path)
    restored.tick(0)
    assert restored.pending_ai is None
    assert restored.board.peek().uci() == "e2e4"
    assert play(restored, "e7", "e5")
