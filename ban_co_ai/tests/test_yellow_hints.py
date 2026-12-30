import chess
import pytest
from game import Game, occupied
from protocol import SensorReport

@pytest.mark.parametrize("fen,source,targets", [
    (chess.STARTING_FEN,"e2",["e3","e4"]),
    (chess.STARTING_FEN,"g1",["f3","h3"]),
    (chess.STARTING_FEN,"a1",[]),
    ("4r1k1/8/8/8/8/8/4R3/4K3 w - - 0 1","e2",["e3","e4","e5","e6","e7","e8"]),
    ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1","e5",["e6","d6"]),
    ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1","a7",["a8"]),
])
def test_lifted_piece_legal_hints(fen, source, targets):
    game=Game(board=chess.Board(fen))
    mask=occupied(game.board) & ~(1<<chess.parse_square(source))
    game.receive(SensorReport(1,mask,0,mask,1.0))
    game.synced=True
    assert game.legal_hint_mask()==sum(1<<chess.parse_square(s) for s in targets)
    assert game.board.fen()==fen

def test_hints_clear_on_replace_disconnect_and_multiple_lifts():
    game=Game()
    baseline=occupied(game.board)
    game.receive(SensorReport(1,baseline & ~chess.BB_E2,0,0,1))
    game.synced=True
    assert game.legal_hint_mask()
    game.receive(SensorReport(2,baseline,0,0,2))
    assert not game.legal_hint_mask()
    game.receive(SensorReport(3,baseline & ~chess.BB_E2 & ~chess.BB_D2,0,0,3))
    assert not game.legal_hint_mask()
    game.receive(SensorReport(4,baseline & ~chess.BB_E2,chess.BB_E2,0,4))
    assert not game.legal_hint_mask()
    game.disconnect()
    assert not game.legal_hint_mask()
