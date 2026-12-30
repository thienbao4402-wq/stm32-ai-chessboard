"""Chuyển trạng thái có/không quân thành nước cờ; không suy đoán loại quân từ Hall."""
import json
import os
from pathlib import Path
import chess
import chess.pgn
from protocol import MASK64, SensorReport
from chess_clock import ChessClock

def occupied(board):
    return int(board.occupied)

def after_mask(board, move):
    copy = board.copy(stack=False)
    copy.push(move)
    return occupied(copy)

def affected_squares(board, move):
    mask = (1 << move.from_square) | (1 << move.to_square)
    if board.is_en_passant(move):
        mask |= 1 << (move.to_square-8 if board.turn else move.to_square+8)
    if board.is_castling(move):
        rank = chess.square_rank(move.from_square)
        kingside = move.to_square > move.from_square
        mask |= 1 << chess.square(7 if kingside else 0, rank)
        mask |= 1 << chess.square(5 if kingside else 3, rank)
    return mask

class Game:
    def __init__(self, human_color=chess.WHITE, settle=0.65, state_path=None, board=None, clock_seconds=None):
        self.board = board.copy(stack=True) if board else chess.Board()
        self.human_color = human_color
        self.settle = settle
        self.state_path = Path(state_path) if state_path else None
        self.pending_ai = None
        self.draw_claimed = False
        self.promote_to = chess.QUEEN
        self.connected = False
        self.synced = False
        self.report = None
        self.stable_since = None
        self.last_change = 0.0
        self.emptied = 0
        self.green = 0
        self.red = 0
        self.candidates = []
        self.status = "Chờ STM32; xếp bàn cờ theo vị trí trên màn hình."
        self.last_san = ""
        self.revision = 0
        self.save_error = ""
        self.clock = ChessClock(clock_seconds) if clock_seconds is not None else None

    @property
    def ended(self):
        return (self.clock is not None and self.clock.flagged is not None) or self.draw_claimed or self.board.is_game_over()

    @property
    def result(self):
        if self.clock and self.clock.flagged is not None:
            winner = not self.clock.flagged
            if self.board.has_insufficient_material(winner):
                return "1/2-1/2"
            return "1-0" if winner else "0-1"
        return "1/2-1/2" if self.draw_claimed else self.board.result()

    @property
    def end_message(self):
        if self.clock and self.clock.flagged is not None:
            loser = "Trắng" if self.clock.flagged else "Đen"
            if self.result == "1/2-1/2":
                return f"{loser} hết giờ. Hòa: bên còn giờ không đủ vật chất chiếu hết."
            winner = "Đen" if self.clock.flagged else "Trắng"
            return f"{loser} hết giờ. {winner} thắng ({self.result})."
        return "Hòa đã xác nhận." if self.draw_claimed else f"Kết thúc: {self.result}"

    def update_clock(self, now=None):
        if self.clock is None:
            return not self.ended
        if self.ended:
            self.clock.pause(now)
            return False
        if self.clock.update(now) is not None:
            self.revision += 1
            self.pending_ai = None
            self.candidates = []
            self.green = self.red = 0
            self.status = self.end_message
            self.safe_save()
            return False
        return True

    def sync_clock(self, allowed, now=None):
        if self.clock is None:
            return
        now = self.clock.now() if now is None else now
        alive = self.update_clock(now)
        if alive and allowed and self.pending_ai is None:
            self.clock.run(self.board.turn, now)
        else:
            self.clock.pause(now)

    def pause_clock(self, now=None):
        self.sync_clock(False, now)

    def disconnect(self, reason="Mất UART: dừng nhận nước đi."):
        self.pause_clock()
        self.connected = False
        self.synced = False
        self.stable_since = None
        self.emptied = 0
        self.candidates = []
        self.green = self.red = 0
        self.status = reason

    def receive(self, report: SensorReport):
        self.connected = True
        previous = self.report
        self.report = report
        if previous is None or report.occupied != previous.occupied:
            self.last_change = report.received_at
        if report.unstable:
            self.stable_since = None
        elif self.stable_since is None:
            self.stable_since = report.received_at
        if self.synced:
            # Chỉ lưu sự kiện nhấc ở ô đang chắc chắn ổn định.
            self.emptied |= occupied(self.board) & ~report.occupied & ~report.unstable & MASK64

    def legal_candidates(self):
        moves = [self.pending_ai] if self.pending_ai else list(self.board.legal_moves)
        return [m for m in moves if m is not None and (not m.promotion or m.promotion == self.promote_to or self.pending_ai is not None)]

    def legal_hint_mask(self):
        if (not self.connected or not self.synced or self.report is None
                or self.report.unstable or self.pending_ai or self.ended
                or self.board.turn != self.human_color):
            return 0
        baseline = occupied(self.board)
        if self.report.occupied & ~baseline:
            return 0
        lifted = (baseline & ~self.report.occupied
                  & self.board.occupied_co[self.human_color])
        if lifted.bit_count() != 1:
            return 0
        source = lifted.bit_length() - 1
        destinations = 0
        for move in self.board.legal_moves:
            if move.from_square == source:
                destinations |= 1 << move.to_square
        return destinations

    def enough_evidence(self, move):
        if not self.emptied & (1 << move.from_square):
            return False
        if self.board.is_capture(move) and not self.board.is_en_passant(move):
            return bool(self.emptied & (1 << move.to_square))
        return True

    def tick(self, now):
        if not self.update_clock(now):
            self.status = self.end_message
            return
        if not self.connected or self.report is None:
            return
        mask = self.report.occupied
        baseline = occupied(self.board)
        if self.report.unstable or self.stable_since is None:
            self.candidates = []
            self.status = "Hall chưa ổn định: giữ trạng thái đã xác nhận."
            return
        if now-self.stable_since < self.settle or now-self.last_change < self.settle:
            self.candidates = []
            self.status = "Đang chờ thao tác ổn định..."
            return
        if not self.synced:
            self.red = baseline ^ mask
            self.green = 0
            self.candidates = []
            if mask == baseline:
                self.synced = True
                self.emptied = 0
                self.status = "Bàn vật lý đã khớp."
            else:
                self.status = "Xếp lại các ô đỏ theo bàn ảo để đồng bộ."
            return
        if self.ended:
            self.red = baseline ^ mask
            self.status = self.end_message
            return
        if self.board.turn != self.human_color and self.pending_ai is None:
            self.red = baseline ^ mask
            self.status = "AI đang tính; giữ nguyên bàn cờ."
            return
        if mask == baseline:
            self.emptied = 0
            self.candidates = []
            self.red = 0
            if self.pending_ai:
                self.green = affected_squares(self.board, self.pending_ai)
                self.status = "Di chuyển quân AI: " + self.board.san(self.pending_ai)
            else:
                self.status = "Lượt bạn: nhấc quân rồi đặt vào ô đến." + (" Vua đang bị chiếu." if self.board.is_check() else "")
            return
        legal = self.legal_candidates()
        self.candidates = [m for m in legal if after_mask(self.board, m) == mask and self.emptied & (1 << m.from_square)]
        evidenced = [m for m in self.candidates if self.enough_evidence(m)]
        if len(evidenced) == 1:
            self.commit(evidenced[0])
            return
        if self.candidates:
            self.green = 0
            for m in self.candidates:
                self.green |= affected_squares(self.board, m)
            self.red = 0
            self.status = "Ăn quân chưa đủ dấu hiệu: chọn nước trên màn hình và xác nhận."
            return
        difference = baseline ^ mask
        intermediate = [m for m in legal if not difference & ~affected_squares(self.board, m)]
        if intermediate:
            self.red = 0
            self.green = 0
            for m in intermediate:
                self.green |= (1 << m.from_square) | (1 << m.to_square)
            self.status = "Đang di chuyển; ô xanh là vị trí hợp lệ."
        else:
            self.green = 0
            self.red = difference | self.emptied
            self.status = "Nước đi không hợp lệ: đưa quân về các ô trên bàn ảo."

    def confirm(self, uci, now):
        if not self.connected or not self.synced or self.report is None or now-self.report.received_at > 1.5 or self.report.unstable or self.stable_since is None or now-self.stable_since < self.settle or now-self.last_change < self.settle:
            return False
        move = chess.Move.from_uci(uci)
        if move not in self.candidates or move not in self.board.legal_moves or after_mask(self.board, move) != self.report.occupied:
            return False
        return self.commit(move)

    def set_ai(self, uci):
        now = self.clock.now() if self.clock else None
        if not self.update_clock(now):
            return False
        move = chess.Move.from_uci(uci)
        if self.board.turn == self.human_color or move not in self.board.legal_moves:
            raise ValueError("Nước AI không hợp lệ với ván hiện tại")
        self.pending_ai = move
        self.emptied = 0
        self.green = affected_squares(self.board, move)
        self.red = 0
        self.status = "Di chuyển quân AI: " + self.board.san(move)
        self.pause_clock(now)  # Moving the AI's physical piece is not AI thinking time.
        self.safe_save()
        return True

    def commit(self, move):
        now = self.clock.now() if self.clock else None
        if not self.update_clock(now):
            return False
        if self.clock:
            self.clock.pause(now)
        self.last_san = self.board.san(move)
        self.green = affected_squares(self.board, move)
        self.red = 0
        self.board.push(move)
        self.pending_ai = None
        self.emptied = 0
        self.candidates = []
        self.revision += 1
        self.status = "Đã nhận nước: " + self.last_san
        self.sync_clock(self.connected and self.synced)
        self.safe_save()
        return True

    def claim_draw(self):
        now = self.clock.now() if self.clock else None
        if not self.update_clock(now):
            return False
        if not self.synced or self.report is None or self.report.unstable or self.report.occupied != occupied(self.board) or self.ended or not self.board.can_claim_draw():
            return False
        self.draw_claimed = True
        self.revision += 1
        self.pause_clock(now)
        self.safe_save()
        return True

    def safe_save(self):
        try:
            self.save()
            self.save_error = ""
        except OSError as error:
            self.save_error = f"Không lưu được ván: {error}"

    def save(self):
        if self.state_path is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        root = self.board.root()
        data = {"version":1, "initial_fen":root.fen(), "moves":[m.uci() for m in self.board.move_stack], "pending_ai":self.pending_ai.uci() if self.pending_ai else None, "human_color":"white" if self.human_color else "black", "draw_claimed":self.draw_claimed}
        data["clock"] = self.clock.to_dict() if self.clock else None
        temporary = self.state_path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, self.state_path)

    @classmethod
    def load(cls, path, settle=0.65):
        data = json.loads(Path(path).read_text(encoding="utf8"))
        if data.get("version") != 1 or data.get("human_color") not in ("white", "black"):
            raise ValueError("File ván không đúng định dạng")
        board = chess.Board(data["initial_fen"])
        if not board.is_valid(): raise ValueError("Vị trí khởi đầu không hợp lệ")
        for uci in data["moves"]:
            move = chess.Move.from_uci(uci)
            if move not in board.legal_moves: raise ValueError("Lịch sử chứa nước sai luật")
            board.push(move)
        game = cls(data["human_color"] == "white", settle, path, board)
        game.draw_claimed = bool(data.get("draw_claimed", False))
        if data.get("clock") is not None:
            game.clock = ChessClock.from_dict(data["clock"])
        if data.get("pending_ai"):
            move = chess.Move.from_uci(data["pending_ai"])
            if game.ended or board.turn == game.human_color or move not in board.legal_moves:
                raise ValueError("Nước AI đang chờ không hợp lệ")
            game.pending_ai = move
        return game

    def export_pgn(self, path):
        pgn = chess.pgn.Game.from_board(self.board)
        pgn.headers["White"] = "Nguoi choi" if self.human_color else "Minimax AI"
        pgn.headers["Black"] = "Minimax AI" if self.human_color else "Nguoi choi"
        pgn.headers["Event"] = "Ban co vua thong minh"
        pgn.headers["Result"] = self.result
        if self.clock:
            pgn.headers["TimeControl"] = f"{self.clock.initial_seconds:g}+0"
            if self.clock.flagged is not None:
                pgn.headers["Termination"] = "time forfeit"
        Path(path).write_text(str(pgn)+"\n", encoding="utf8")
