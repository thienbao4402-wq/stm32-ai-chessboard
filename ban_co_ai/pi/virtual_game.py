"""Chơi trực tiếp bằng chuột, dùng chung luật và lưu ván với bàn vật lý."""
import chess
from game import Game


class VirtualGame(Game):
    selected_square = None

    def tick(self, now):
        self.connected = self.synced = True
        if not self.update_clock(now):
            self.status = self.end_message
            return
        if self.pending_ai is not None:
            self.commit(self.pending_ai)
        if self.ended:
            self.status = self.end_message
        elif self.board.turn != self.human_color:
            self.status = "AI đang tính nước đi..."
        elif self.selected_square is not None:
            self.status = "Chọn ô đến có dấu xanh. Q/R/B/N để chọn quân phong cấp."
        else:
            self.status = "Lượt bạn: bấm chọn quân rồi bấm ô đến."
        if not self.ended and self.board.is_check():
            self.status += " Vua đang bị chiếu."

    def click_square(self, square):
        if self.ended or self.board.turn != self.human_color:
            return False
        piece = self.board.piece_at(square)
        if piece and piece.color == self.human_color:
            self.selected_square = None if self.selected_square == square else square
            return False
        if self.selected_square is None:
            return False
        move = chess.Move(self.selected_square, square)
        if self.board.piece_type_at(self.selected_square) == chess.PAWN and chess.square_rank(square) in (0, 7):
            move.promotion = self.promote_to
        if move not in self.board.legal_moves:
            return False
        return self.commit(move)

    def commit(self, move):
        committed = super().commit(move)
        self.selected_square = None
        return committed

    def set_ai(self, uci):
        if super().set_ai(uci):
            return self.commit(self.pending_ai)
        return False

    def claim_draw(self):
        now = self.clock.now() if self.clock else None
        if not self.update_clock(now) or not self.board.can_claim_draw():
            return False
        self.draw_claimed = True
        self.revision += 1
        self.pause_clock(now)
        self.safe_save()
        return True
