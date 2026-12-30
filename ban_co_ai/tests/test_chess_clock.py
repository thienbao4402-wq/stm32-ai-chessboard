import json
import threading
import time

import chess
import pytest

from ai import Engine
from chess_clock import ChessClock, clock_text
from game import Game, occupied, after_mask
from protocol import SensorReport
from virtual_game import VirtualGame


class FakeTime:
    value = 100.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def timed_game(cls=VirtualGame, **kwargs):
    game = cls(clock_seconds=60, **kwargs)
    now = FakeTime()
    game.clock.now = now
    game.connected = game.synced = True
    game.sync_clock(True)
    return game, now


def test_switch_pause_and_expiry():
    now = FakeTime()
    clock = ChessClock(60, now)
    clock.run(chess.WHITE)
    now.advance(3.25)
    clock.run(chess.BLACK)
    now.advance(7)
    clock.pause()
    now.advance(1000)
    clock.update()
    assert clock.remaining == {True: 56.75, False: 53}
    clock.run(chess.BLACK)
    now.advance(100)
    assert clock.update() is chess.BLACK
    clock.run(chess.WHITE)
    assert clock.active is None
    assert clock.remaining == {True: 56.75, False: 0}
    assert clock_text(0) == "00:00"
    assert clock_text(.01) == "00:01"
    assert clock_text(599.01) == "10:00"


@pytest.mark.parametrize("seconds", [0, -1, True, None, "60", float("inf"), float("nan")])
def test_invalid_time(seconds):
    with pytest.raises(ValueError):
        ChessClock(seconds)


def test_both_sides_charge_only_their_turn_and_save_pause(tmp_path):
    path = tmp_path / "game.json"
    game, now = timed_game(state_path=path)
    now.advance(6)
    assert game.commit(chess.Move.from_uci("e2e4"))
    assert game.clock.active is chess.BLACK
    now.advance(2)
    assert game.set_ai("e7e5")
    assert game.clock.active is chess.WHITE
    now.advance(4)
    game.pause_clock()
    game.save()
    assert game.clock.remaining == {True: 50, False: 58}
    now.advance(5000)
    restored = VirtualGame.load(path)
    restored.clock.now = now
    restored.clock.update()
    assert restored.clock.remaining == {True: 50, False: 58}
    assert restored.clock.active is None
    assert restored.board.fen() == game.board.fen()


@pytest.mark.parametrize("human", [chess.WHITE, chess.BLACK])
def test_first_clock_is_white_for_either_player(human):
    game, now = timed_game(human_color=human)
    now.advance(2)
    game.update_clock()
    assert game.clock.active is chess.WHITE
    assert game.clock.remaining == {True: 58, False: 60}


def test_no_clock_until_physical_board_synced_and_during_disconnect():
    game = Game(clock_seconds=60, settle=0)
    now = FakeTime()
    game.clock.now = now
    game.sync_clock(False)
    now.advance(100)
    game.receive(SensorReport(1, occupied(game.board), 0, 0, now()))
    game.tick(now())
    game.sync_clock(game.connected and game.synced)
    assert game.clock.remaining[True] == 60
    now.advance(5)
    game.disconnect()
    now.advance(100)
    game.sync_clock(False)
    assert game.clock.remaining[True] == 55
    assert game.clock.active is None


def test_hall_movement_counts_but_moving_ai_piece_does_not():
    game, now = timed_game(Game, settle=0)
    baseline = occupied(game.board)
    now.advance(2)
    game.receive(SensorReport(1, baseline & ~(1 << chess.E2), 1 << chess.E2, 0, now()))
    game.tick(now())
    game.sync_clock(game.synced and game.connected)
    assert game.clock.active is chess.WHITE
    now.advance(3)
    game.receive(SensorReport(2, baseline & ~(1 << chess.E2), 0, 0, now()))
    game.tick(now())
    game.receive(SensorReport(3, after_mask(game.board, chess.Move.from_uci("e2e4")), 0, 0, now()))
    game.tick(now())
    assert game.clock.remaining[True] == 55
    now.advance(2)
    game.set_ai("e7e5")
    assert game.clock.remaining[False] == 58
    assert game.clock.active is None
    now.advance(300)
    game.sync_clock(True)
    assert game.clock.remaining == {True: 55, False: 58}
    game.receive(SensorReport(4, occupied(game.board) & ~(1 << chess.E7), 0, 0, now()))
    game.tick(now())
    game.receive(SensorReport(5, after_mask(game.board, game.pending_ai), 0, 0, now()))
    game.tick(now())
    assert game.clock.active is chess.WHITE
    assert game.clock.remaining == {True: 55, False: 58}


@pytest.mark.parametrize("human", [chess.WHITE, chess.BLACK])
def test_timeout_rejects_late_human_or_ai_move_and_persists(tmp_path, human):
    path = tmp_path / "game.json"
    game, now = timed_game(human_color=human, state_path=path)
    revision = game.revision
    now.advance(61)
    if human:
        game.click_square(chess.E2)
        assert not game.click_square(chess.E4)
    else:
        assert not game.set_ai("e2e4")
    assert not game.board.move_stack
    assert game.ended and game.result == "0-1"
    assert game.clock.flagged is chess.WHITE
    assert game.revision == revision + 1
    assert game.clock.active is None
    restored = VirtualGame.load(path)
    assert restored.ended and restored.result == "0-1"
    game.export_pgn(tmp_path / "result.pgn")
    pgn = (tmp_path / "result.pgn").read_text(encoding="utf-8")
    assert '[Termination "time forfeit"]' in pgn
    assert '[Result "0-1"]' in pgn
    assert '[TimeControl "60+0"]' in pgn


def test_black_timeout_is_detected_even_though_color_is_false():
    game, now = timed_game()
    game.commit(chess.Move.from_uci("e2e4"))
    now.advance(61)
    assert not game.update_clock()
    assert game.clock.flagged is chess.BLACK
    assert game.result == "1-0"


def test_timeout_draw_when_other_side_only_has_king():
    board = chess.Board("7k/8/8/8/8/8/P7/7K w - - 0 1")
    game, now = timed_game(board=board)
    now.advance(61)
    game.update_clock()
    assert game.result == "1/2-1/2"
    assert "Hòa" in game.end_message


def test_checkmate_stops_both_clocks():
    game, now = timed_game(board=chess.Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1"))
    now.advance(2)
    game.commit(chess.Move.from_uci("f7g7"))
    assert game.board.is_checkmate()
    assert game.clock.active is None
    now.advance(100)
    game.update_clock()
    assert game.result == "1-0"
    assert game.clock.flagged is None
    assert game.clock.remaining == {True: 58, False: 60}


def test_legacy_save_stays_untimed(tmp_path):
    path = tmp_path / "legacy.json"
    game = VirtualGame(state_path=path)
    game.save()
    data = json.loads(path.read_text())
    del data["clock"]
    path.write_text(json.dumps(data))
    restored = VirtualGame.load(path)
    assert restored.clock is None
    assert not restored.ended


def test_cancelled_search_returns_promptly_and_preserves_board():
    cancelled = threading.Event()
    cancelled.set()
    board = chess.Board()
    before = board.fen()
    start = time.monotonic()
    # [KLTN-18] Gọi Engine.search() trong kiểm thử để kiểm tra lệnh hủy và việc giữ nguyên thế cờ.
    result = Engine(30, cancel_event=cancelled).search(board, 8)
    assert time.monotonic() - start < 1
    assert result.depth == 0
    assert chess.Move.from_uci(result.move) in board.legal_moves
    assert board.fen() == before
