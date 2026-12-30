"""Minimax viết trực tiếp; alpha-beta là tùy chọn cắt tỉa, không dùng Stockfish."""
from dataclasses import dataclass
import time
import chess
# ========== ========== ========== ========== ==========
# GIÁ TRỊ QUÂN CỜ · Lấy một tốt làm mốc 100 điểm.
# Vua có giá trị vật chất 0 vì terminal() xử lý chiếu hết riêng bằng điểm MATE.
# ========== ========== ========== ========== ==========
# [KLTN-01] V là điểm vật chất theo loại quân, lấy Tốt làm đơn vị 100 điểm.
# Tốt 100, Mã 320, Tượng 330, Xe 500, Hậu 900, Vua 0.
# Vua không được đem đổi quân. Thắng do chiếu hết được tính riêng trong terminal().
VALUE = {chess.PAWN:100, chess.KNIGHT:320, chess.BISHOP:330, chess.ROOK:500, chess.QUEEN:900, chess.KING:0}
# [KLTN-02] H = MATE = 100000, đủ lớn để điểm chiếu hết lấn át lợi thế vật chất và vị trí.
MATE = 100000

@dataclass
class SearchResult:
    move: str | None
    score: int
    depth: int  # Độ sâu hoàn thành của vòng cuối cùng đã duyệt xong.
    nodes: int  # Tổng số lần vào minimax() và quiescence() trong lượt tìm này.
    seconds: float  # Số giây đo được trong search(), không tính lúc chờ chuyển quân.

# [KLTN-15] SearchTimeout báo dừng tìm kiếm khi hết giờ hoặc có yêu cầu hủy.
class SearchTimeout(Exception):
    pass

class Engine:
    def __init__(self, seconds=2.0, alpha_beta=True, cancel_event=None):
        # [KLTN-15] Thời lượng cho một lần tìm là max(0,02 giây, seconds) với seconds do bên gọi cấp.
        self.seconds = max(0.02, seconds)
        self.alpha_beta = alpha_beta
        # [KLTN-16] Khởi tạo N = nodes = 0 khi tạo Engine. search() đặt lại N cho từng lượt.
        self.nodes = 0
        self.cancel_event = cancel_event
    # ========== ========== ========== ========== ==========
    # [KLTN-02] [KLTN-18] KẾT THÚC VÁN — Chấm điểm chiếu hết hoặc hòa.
    # ========== ========== ========== ========== ==========
    def terminal(self, board, ply):
        if board.is_checkmate():
            # [KLTN-02] Với thế s, p = ply tính từ gốc, T(s,p) = H − p nếu Trắng thắng, −H + p nếu Đen thắng.
            # board.turn là bên bị chiếu hết. Đếm p theo nửa nước để ưu tiên thắng sớm, trì hoãn thua.
            return -MATE + ply if board.turn == chess.WHITE else MATE - ply
        # Không tự nhận hòa 3 lần/50 nước có thể claim ở một nước khác.
        if board.is_stalemate() or board.is_insufficient_material() or board.is_seventyfive_moves() or board.is_fivefold_repetition() or board.is_repetition(3) or board.halfmove_clock >= 100:
            # [KLTN-02] T(s,p) = 0 khi hòa. AI cũng chấm 0 nếu thế hiện tại đã lặp 3 lần
            # hoặc halfmove_clock ≥ 100 (100 nửa nước không đi tốt hay bắt quân).
            return 0
        # [KLTN-02] None báo còn phải xét tiếp, khác với điểm hòa bằng 0.
        return None
    # ========== ========== ========== ========== ==========
    # ĐÁNH GIÁ THẾ CỜ · Điểm dương có lợi cho Trắng, điểm âm có lợi cho Đen.
    # Ngoài giá trị quân, còn tính vị trí như mức tiến của tốt và độ gần trung tâm của mã, tượng.
    # ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ==========
    # [KLTN-06] [KLTN-18] Định nghĩa evaluate(board). E(s) là điểm tĩnh của thế s theo góc nhìn Trắng.
    def evaluate(self, board):
        # [KLTN-06] score bắt đầu từ 0. Với mỗi quân, cộng V (VALUE) và P (positional), nhân +1 cho Trắng, −1 cho Đen.
        score = 0
        for square, piece in board.piece_map().items():
            # [KLTN-03] [KLTN-04] x = file là chỉ số cột a…h, y = rank là chỉ số hàng 1…8. Cả hai chạy từ 0 tới 7.
            file, rank = chess.square_file(square), chess.square_rank(square)
            # [KLTN-03] A = advance đo mức tiến từ hàng cuối của mỗi bên. piece.color cho biết màu quân.
            # Trắng (True) dùng A = y, Đen (False) dùng A = 7 − y để cùng tăng theo hướng tiến.
            advance = rank if piece.color else 7-rank
            # [KLTN-04] C = center = 7 − |2x − 7| − |2y − 7|. abs() lấy trị tuyệt đối của độ lệch.
            # C = 5 ở bốn ô giữa, −7 ở góc. Thưởng gần tâm giúp ưu tiên vị trí dễ kiểm soát nhiều ô.
            center = 7 - abs(2*file-7) - abs(2*rank-7)
            # [KLTN-05] P = positional là điểm vị trí. Hậu giữ P = 0 vì không có nhánh riêng.
            # Các hệ số dưới đây là trọng số kinh nghiệm cố định, không được học trong chương trình.
            positional = 0
            if piece.piece_type == chess.PAWN:
                # [KLTN-05] Tốt có P = 7A + 2 max(0,C). Thưởng 7 điểm mỗi hàng tiến và 2 mỗi đơn vị C dương. ========== ========== ========== ========== ========== ==========
                positional = advance*7 + max(0, center)*2
            elif piece.piece_type in (chess.KNIGHT, chess.BISHOP):
                # [KLTN-05] Mã và Tượng có P = 5C. Mỗi đơn vị C tương ứng 5 điểm. C âm làm giảm điểm ở xa tâm. ========== ========== ========== ========== ========== ==========
                positional = center*5
            elif piece.piece_type == chess.ROOK:
                # [KLTN-05] Xe có P = 2A. Thưởng nhẹ 2 điểm mỗi hàng tiến về phía đối thủ. ========== ========== ========== ========== ========== ========== ========== ==========
                positional = advance*2
            elif piece.piece_type == chess.KING:
                # [KLTN-05] Vua có P = 15 nếu A < 2 và x ∈ {1,2,6}, còn lại P = 0.
                # Thưởng 15 điểm khi vua ở hai hàng sân nhà trên cột b, c hoặc g. Đây là dấu hiệu an toàn gần đúng.
                positional = 15 if advance < 2 and file in (1,2,6) else 0
            # ========== ========== ========== ========== ==========
            # [KLTN-06] TỔNG ĐIỂM — E(s) = Σ Trắng(V + P) − Σ Đen(V + P).
            # ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ==========
            score += (VALUE[piece.piece_type]+positional) * (1 if piece.color else -1)# ========== ========== ========== CÔNG THỨC ĐIỂM ĐÁNH GIÁ THẾ CỜ ========== ========== ==========
        return score
    # ========== ========== ========== ========== ==========
    # ĐẾM NÚT · Mỗi lần vào Minimax hoặc tìm kiếm yên tĩnh đều gọi tick().
    # ========== ========== ========== ========== ==========
    # [KLTN-16] [KLTN-18] Định nghĩa tick(). Đếm lượt vào hàm tìm kiếm rồi kiểm tra điều kiện dừng.
    def tick(self):
        # [KLTN-16] N ← N + 1 cho mỗi lần vào minimax() hoặc quiescence(), kể cả lần phát hiện hết giờ.
        # Đếm lượt gọi, không đếm thế cờ duy nhất. Nút gốc trong search() không gọi tick().
        self.nodes += 1
        # [KLTN-15] Khi có lệnh hủy hoặc đồng hồ đơn điệu đạt deadline, ném SearchTimeout về search().
        # Đây là ngắt cả vòng tìm đang chạy, khác với cắt một nhánh theo α và β.
        if (self.cancel_event is not None and self.cancel_event.is_set()) or time.monotonic() >= self.deadline:
            raise SearchTimeout
    # ========== ========== ========== ========== ==========
    # SẮP XẾP NƯỚC ĐI · Xét sớm các nước ăn quân, phong cấp hoặc chiếu để dễ cắt nhánh.
    # ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ========== ==========
    # [KLTN-18] Định nghĩa ordered(). Xếp các nước theo điểm ưu tiên giảm dần để dễ cắt tỉa sớm.
    def ordered(self, board, moves):
        def key(move):
            attacker = board.piece_type_at(move.from_square) or chess.PAWN
            victim = board.piece_type_at(move.to_square) or (chess.PAWN if board.is_en_passant(move) else None)
            # [KLTN-18] Điểm xếp thứ tự cộng phần bắt quân (10000 + 10V quân bị bắt − V quân bắt),
            # giá trị quân phong cấp và 30 nếu chiếu. Điểm này chỉ dùng để sắp nước, tách khỏi E(s).
            return (10000 + 10*VALUE[victim]-VALUE[attacker] if victim else 0) + (VALUE[move.promotion] if move.promotion else 0) + (30 if board.gives_check(move) else 0)
        return sorted(moves, key=key, reverse=True)
    # ========== ========== ========== ========== ==========
    # TÌM KIẾM YÊN TĨNH · Xét thêm tối đa 3 nửa nước chiến thuật ở biên độ sâu.
    # Khi bị chiếu, xét mọi cách thoát chiếu hợp lệ trong giới hạn còn lại.
    # ========== ========== ========== ========== ==========
    # [KLTN-07] [KLTN-18] Định nghĩa quiescence(). Mở rộng tối đa remaining = 3 nửa nước sau độ sâu chính
    # để hạn chế đánh giá nhầm giữa một chuỗi đổi quân hoặc lúc đang bị chiếu.
    def quiescence(self, board, alpha, beta, ply, remaining=3): #========== ========== ========== ========== ========== ========== ========== ========== ========== ==========
        # [KLTN-16] [KLTN-18] Gọi tick() để cộng cả nút tìm kiếm tĩnh vào tổng N và kiểm tra giờ.
        self.tick()
        # [KLTN-07] [KLTN-18] Gọi terminal() trước. Nếu đã chiếu hết hoặc hòa thì trả T(s,p) ngay.
        terminal = self.terminal(board, ply)
        if terminal is not None:
            return terminal
        # [KLTN-06] [KLTN-07] [KLTN-18] Gọi evaluate() lấy stand = E(s), điểm tĩnh của thế hiện tại.
        stand = self.evaluate(board)
        # [KLTN-07] Khi remaining ≤ 0, trả stand kể cả khi đang bị chiếu, sau khi đã loại thế kết thúc.
        if remaining <= 0:
            return stand
        maximizing = board.turn == chess.WHITE
        in_check = board.is_check()
        # [KLTN-07] Nếu không bị chiếu, dùng stand làm mốc (stand pat). Khi bị chiếu, bắt buộc xét nước thoát chiếu
        # nên khởi tạo best ở cực thấp cho MAX hoặc cực cao cho MIN. ========== ========== ========== ========== ========== ========== ========== ========== ==========
        best = (-MATE*2 if maximizing else MATE*2) if in_check else stand
        if self.alpha_beta and not in_check:
            if maximizing:
                # [KLTN-07] [KLTN-13] Không bị chiếu và bật cắt tỉa. MAX đã có stand ≥ β nên trả best ngay.
                if best >= beta: return best
                # [KLTN-11] α ← max(α, v). Dùng v = best = stand làm cận dưới cho MAX trước khi đi thử.
                alpha = max(alpha, best)
            else:
                # [KLTN-07] [KLTN-13] MIN đã có stand ≤ α nên trả best ngay, không cần thử tiếp các nước chiến thuật.
                if best <= alpha: return best
                # [KLTN-12] β ← min(β, v). Dùng v = best = stand làm cận trên cho MIN trước khi đi thử.
                beta = min(beta, best)
        # [KLTN-07] Khi bị chiếu, xét mọi nước hợp lệ. Bình thường chỉ xét nước bắt quân hoặc phong cấp.
        # Nếu danh sách rỗng, vòng lặp bị bỏ qua và hàm trả best.
        moves = [m for m in board.legal_moves if in_check or board.is_capture(m) or m.promotion]
        # [KLTN-07] [KLTN-18] Gọi ordered() để sắp các nước đã lọc trước khi duyệt.
        for move in self.ordered(board, moves):
            # [KLTN-07] Đi thử một nước trên bàn tìm kiếm để chuyển sang thế con.
            board.push(move)
            try:
                # [KLTN-07] [KLTN-18] Gọi lại quiescence() ở thế con. ply tăng 1, số nửa nước được mở rộng giảm 1.
                score = self.quiescence(board, alpha, beta, ply+1, remaining-1)
            finally:
                # [KLTN-07] Hoàn tác trong finally để khôi phục thế cha kể cả khi tìm kiếm bị ngắt.
                board.pop()
            # [KLTN-09] Trong tìm kiếm tĩnh, Trắng lấy max(best, score), Đen lấy min(best, score).
            best = max(best, score) if maximizing else min(best, score)
            if self.alpha_beta:
                # [KLTN-11] α ← max(α, best). Nâng cận dưới sau khi MAX xét thêm một nước.
                if maximizing: alpha = max(alpha, best)
                # [KLTN-12] β ← min(β, best). Hạ cận trên sau khi MIN xét thêm một nước.
                else: beta = min(beta, best)
                # [KLTN-07] [KLTN-13] Khi α ≥ β, break dừng xét các nước còn lại của nút tĩnh này rồi trả best.
                if alpha >= beta: break
        return best
    # ========== ========== ========== ========== ========== ========== ========== ========== ========== MINIMAX CHẠY======== ========== ========== ========== ==========
    # MINIMAX — Tìm nước đi bằng đệ quy.
    # Trắng chọn điểm cao nhất (MAX), Đen chọn điểm thấp nhất (MIN).
    # depth là số nửa nước còn xét, ply là số nửa nước đã đi từ gốc.
    # ========== ========== ========== ========== ==========
    # [KLTN-08] [KLTN-18] Định nghĩa minimax(). s = board, d = depth còn lại, p = ply đã đi từ gốc.
    # S(s) là tập thế con s′ tạo bởi từng nước hợp lệ từ s. Độ sâu tính theo nửa nước.
    def minimax(self, board, depth, alpha, beta, ply):
        # [KLTN-16] [KLTN-18] Gọi tick() khi vào Minimax. Tại d = 0, nếu gọi tiếp quiescence() thì tính thêm một nút.
        self.tick()
        # [KLTN-02] [KLTN-18] Gọi terminal() lấy T(s,p). Thế kết thúc có điểm ngay, kể cả khi d còn dương.
        terminal = self.terminal(board, ply)
        if terminal is not None: return terminal
        # Đến giới hạn tìm chính, kiểm tra thêm các tình huống chiến thuật.
        # [KLTN-07] [KLTN-18] Tại d = 0, gọi quiescence() thay vì chấm ngay một thế có thể còn biến động chiến thuật.
        if depth == 0: return self.quiescence(board, alpha, beta, ply)
        # [KLTN-09] E(s) dương có lợi cho Trắng nên Trắng chọn MAX, Đen chọn MIN để giảm điểm của Trắng.
        maximizing = board.turn == chess.WHITE
        # [KLTN-09] best là điểm tốt nhất tại nút này. Khởi tạo đủ thấp cho MAX, đủ cao cho MIN.
        best = -MATE*2 if maximizing else MATE*2
        # [KLTN-08] [KLTN-18] board.legal_moves sinh các nước hợp lệ. Gọi ordered() để định thứ tự thử, vẫn giữ đủ nước.
        for move in self.ordered(board, list(board.legal_moves)):
            # [KLTN-08] Thử move bằng push để chuyển s → s′ và đổi bên đến lượt.
            board.push(move)  # Thử nước đang xét trên bàn cờ tìm kiếm.==============================================================================================================
            try:
                # [KLTN-08] [KLTN-18] ĐỆ QUY — Tính score = M(s′, d−1, p+1) cho một thế con s′ ∈ S(s).
                # Mỗi lần đi, depth giảm 1 và ply tăng 1. Lấy max hoặc min các score này để cập nhật best.
                score = self.minimax(board, depth-1, alpha, beta, ply+1)  # Đổi lượt và giảm độ sâu còn lại. ========== ========== CÔNG THỨC MINIMAX ========== ========== ==========
            finally:
                # [KLTN-08] pop() trong finally đưa s′ về s để thử nước kế tiếp từ đúng thế cha, kể cả khi bị ngắt.
                board.pop()  # Hoàn tác trước khi thử nước khác, kể cả khi hết giờ.
            # ========== ========== ========== ========== ==========
            # [KLTN-08] [KLTN-09] MAX / MIN — M(s,d,p) = max (Trắng) hoặc min (Đen) của M(s′,d−1,p+1).
            # ========== ========== ========== ========== ==========
            best = max(best, score) if maximizing else min(best, score) #========== ========== ========== ========== ========== CÔNG THỨC MINIMAX ========== ========== ========== ==========
            # ========== ========== ========== ========== ==========
            # ALPHA-BETA — Bỏ các nhánh không thể cải thiện lựa chọn của nút tổ tiên.
            # [KLTN-13] Bật bằng "alpha_beta": true trong config.json. Khi tắt, vẫn chọn MAX/MIN. ========== ========== ========== CẮT TỈA ALPHA-BETA ========== ========== ========== ==========
            # ========== ========== ========== ========== ==========
            if self.alpha_beta:# ========== ========== ========== ========== ========== ========== ========== CÔNG THỨC CẮT TỈA ALPHA-BETA ========== ========== ==========
                # ========== ========== ========== ========== ==========
                # [KLTN-11] ALPHA — MAX nâng cận dưới α ← max(α, best). ========== ========== ========== ========== ALPHA-BETA ========== ========== ========== ==========
                # ========== ========== ========== ========== ==========
                if maximizing: alpha = max(alpha, best)
                # ========== ========== ========== ========== ==========
                # [KLTN-12] BETA — MIN hạ cận trên β ← min(β, best).
                # ========== ========== ========== ========== ==========
                else: beta = min(beta, best)
                # ========== ========== ========== ========== ==========
                # [KLTN-13] CẮT NHÁNH — Khi α ≥ β, break dừng xét các nước còn lại ở nút này.
                # ========== ========== ========== ========== ==========
                # Cùng độ sâu hoàn tất và cách chấm, điểm gốc giữ nguyên dù nút con có thể chỉ trả một cận.
                # Hết giờ lại gây SearchTimeout và bỏ cả vòng độ sâu đang dở.
                if alpha >= beta: break  # Cắt nhánh tại nút hiện tại.======================================================TRẢ ĐIỂM MINIMAX======================================================
        return best
    # ========== ========== ========== ========== ==========
    # TÌM SÂU DẦN — Tìm nước tốt nhất trong thời gian cho phép.
    # app.py truyền ai_depth và ngân sách tính một nước từ config.json.
    # ========== ========== ========== ========== ==========
    # [KLTN-14] [KLTN-18] Định nghĩa search(). max_depth là độ sâu chính tối đa, mặc định 4 nửa nước.
    # Khi chơi, app.py truyền ai_depth từ cấu hình và thế cờ có lịch sử nước đi.
    def search(self, board, max_depth=4):
        board = board.copy(stack=True)
        # [KLTN-15] start là mốc giây sau khi sao chép bàn cờ. time.monotonic() không lùi khi chỉnh giờ hệ thống.
        start = time.monotonic()  # Dùng đồng hồ đơn điệu để đo số giây tìm nước.
        # [KLTN-15] deadline = start + self.seconds là hạn tìm nước. tick() kiểm tra hạn khi vào mỗi nút.
        self.deadline = start+self.seconds
        # [KLTN-16] N = 0 ở đầu mỗi search(). Cộng mọi độ sâu, cả nút tĩnh và phần đã duyệt của vòng dở.
        self.nodes = 0  # Đặt lại một lần mỗi lượt, cộng cả phần của vòng chưa xong.
        # [KLTN-08] [KLTN-18] Sinh các nước hợp lệ tại gốc rồi gọi ordered() để sắp thứ tự xét.
        moves = self.ordered(board, list(board.legal_moves))
        # [KLTN-02] [KLTN-18] Gọi terminal() tại gốc với p = 0, trước khi chọn nước dự phòng.
        terminal = self.terminal(board, 0)
        if not moves or terminal is not None:
            # [KLTN-17] Nếu hết nước hợp lệ hoặc đã kết thúc, không chọn nước. Độ sâu và số nút đều bằng 0.
            return SearchResult(None, terminal or 0, 0, 0, time.monotonic()-start)
        # Dự phòng nước hợp lệ đầu tiên nếu chưa kịp hoàn thành độ sâu 1.
        # [KLTN-06] [KLTN-17] [KLTN-18] Dự phòng chosen = moves[0] sau khi sắp xếp, completed = 0. Gọi evaluate()
        # lấy điểm của thế gốc trước khi đi thử. Giữ bộ này nếu chưa xong độ sâu 1.
        chosen, score, completed = moves[0], self.evaluate(board), 0
        # ========== ========== ========== ========== ==========
        # [KLTN-14] TĂNG ĐỘ SÂU — range() tăng d từ 1 tới max_depth, mỗi lần một nửa nước.
        # ========== ========== ========== ========== ==========
        for depth in range(1, max_depth+1):  # Thử từ độ sâu 1 đến ai_depth.
            # [KLTN-17] iteration_move và iteration_score giữ kết quả tạm của riêng độ sâu đang xét.
            iteration_move, iteration_score = chosen, (-MATE*2 if board.turn else MATE*2)
            # ========== ========== ========== ========== ==========
            # [KLTN-10] KHỞI TẠO ALPHA-BETA — Mỗi vòng đặt α = −200000 và β = +200000.
            # ========== ========== ========== ========== ==========
            alpha, beta = -MATE*2, MATE*2
            try:
                # [KLTN-14] Xét chosen trước. Đây là nước dự phòng ở vòng 1 và nước tốt nhất của vòng trước ở các vòng sau.
                root_moves = [chosen] + [m for m in moves if m != chosen]
                for move in root_moves:
                    maximizing = board.turn == chess.WHITE
                    # [KLTN-08] Thử nước gốc để vào thế con đầu tiên, cách gốc một nửa nước.
                    board.push(move)
                    try:
                        # [KLTN-08] [KLTN-18] Gọi minimax() tính value = M(s′, d−1, 1) vì đã đi một nửa nước từ gốc.
                        value = self.minimax(board, depth-1, alpha, beta, 1)
                    finally:
                        # [KLTN-08] Khôi phục thế gốc trước khi xét ứng viên khác, kể cả khi có SearchTimeout.
                        board.pop()
                    # [KLTN-09] [KLTN-17] Tại gốc, chỉ thay nước nếu value > iteration_score cho Trắng hoặc < cho Đen.
                    # Hai nước bằng điểm thì giữ nước xét trước.
                    if (maximizing and value > iteration_score) or (not maximizing and value < iteration_score):
                        iteration_score, iteration_move = value, move
                    if self.alpha_beta:
                        # [KLTN-11] Ở gốc MAX, α ← max(α, v) với v = iteration_score tốt nhất của vòng hiện tại.
                        if maximizing: alpha = max(alpha, iteration_score)
                        # [KLTN-12] Ở gốc MIN, β ← min(β, v) với v = iteration_score thấp nhất của vòng hiện tại.
                        else: beta = min(beta, iteration_score)
                # Chỉ ghi nhận kết quả sau khi hoàn thành toàn bộ vòng ở độ sâu này.
                # [KLTN-14] [KLTN-17] Chốt nước, điểm và completed = d chỉ sau khi xét xong các nước ở gốc của vòng d.
                chosen, score, completed = iteration_move, iteration_score, depth
            # [KLTN-15] [KLTN-17] Hết giờ hoặc bị hủy thì break dừng tìm sâu dần. Bỏ điểm tạm, giữ vòng hoàn tất gần nhất
            # hoặc nước dự phòng nếu completed = 0.
            except SearchTimeout:
                break  # Giữ kết quả vòng đã xong hoặc nước dự phòng.
        # [KLTN-15] [KLTN-17] Trả nước dạng UCI, điểm, độ sâu đã xong, tổng nút và thời gian đo Δt = monotonic() − start (giây).
        return SearchResult(chosen.uci(), score, completed, self.nodes, time.monotonic()-start)

# ========== ========== ========== ========== ==========
# [KLTN-20] TRA NHANH KHI BẢO VỆ — MINIMAX VÀ ALPHA-BETA TRONG ai.py
# ========== ========== ========== ========== ==========
# Ctrl+G rồi nhập số dòng. Nếu số dòng thay đổi, tìm theo mã bằng Ctrl+F.
# Minimax       197 → 204          Alpha-Beta       259 → 213 → 217 → 223
#
# ========== ========== ========== ========== ==========
# 1. MINIMAX — Tính điểm từng thế con và chọn MAX hoặc MIN.
# “Em chỉ cho hội đồng công thức Minimax trong code được không?”
# ========== ========== ========== ========== ==========
#    Mở dòng 197 rồi chỉ dòng 204 trong hàm minimax() (định nghĩa ở dòng 177).
#    “Em tính điểm từng thế con ở dòng 197. Ở dòng 204, em giữ điểm lớn nhất
#     nếu đến lượt Trắng và điểm nhỏ nhất nếu đến lượt Đen.”
#
#    [KLTN-08] Với s′ thuộc tập thế con hợp lệ S(s) của thế s
#       Trắng (MAX)    M(s,d,p) = max M(s′, d−1, p+1)
#       Đen   (MIN)    M(s,d,p) = min M(s′, d−1, p+1)
#    191, 193   Sinh nước hợp lệ rồi đi thử bằng board.push(move).
#    197        Gọi đệ quy. d = depth còn lại giảm 1, p = ply đã đi tăng 1.
#    200        board.pop() khôi phục thế cha để thử nước khác.
#    204        [KLTN-09] So sánh best với score của con vừa xét bằng max/min.
#               best là điểm tốt nhất đến lúc này, score là điểm con vừa xét.
#    187, 87    Trắng là MAX vì hàm đánh giá cộng điểm Trắng và trừ điểm Đen.
#    181–185    Trả điểm nếu thế đã kết thúc. Nếu d = 0 thì gọi quiescence().
#
# ========== ========== ========== ========== ==========
# 2. ALPHA-BETA — Cập nhật hai cận và bỏ qua các nhánh không cần xét.
# “Em khởi tạo, cập nhật và cắt nhánh Alpha-Beta ở đâu?”
# ========== ========== ========== ========== ==========
#    259        [KLTN-10] search() đặt α = −2×MATE, β = 2×MATE ở đầu mỗi vòng.
#               MATE = 100000 ở dòng 14, nên hai cận là −200000 và 200000.
#               Lý thuyết dùng α = −∞ và β = +∞. Hai mốc hữu hạn ở đây bao ngoài miền điểm.
#    209        minimax() kiểm tra tùy chọn self.alpha_beta.
#    213        [KLTN-11] MAX nâng cận dưới bằng α ← max(α, best).
#               MAX đã có thể bảo đảm ít nhất α. Ở đây v = best của MAX.
#    217        [KLTN-12] MIN hạ cận trên bằng β ← min(β, best).
#               MIN đã có thể bảo đảm nhiều nhất β. Ở đây v = best của MIN.
#    223        [KLTN-13] Khi α ≥ β, lệnh break dừng xét nước tại nút này.
#    “Ở dòng 223, em bỏ qua các nước còn lại vì chúng không thể cải thiện
#     lựa chọn của nút tổ tiên. Khi tìm xong cùng độ sâu với cùng cách chấm,
#     điểm Minimax ở gốc được giữ nguyên.”
#
# ========== ========== ========== ========== ==========
# 3. NƯỚC ĐI Ở GỐC — Chọn nước tốt nhất của vòng đã hoàn thành.
# “Dòng nào chọn nước AI thực sự đi?”
# ========== ========== ========== ========== ==========
#    253        Tìm nông trước để sớm có kết quả trọn vẹn nếu không còn đủ giờ cho vòng sâu hơn.
#    269        search() gọi minimax() để lấy điểm của một nước ở gốc.
#    275–276    Nếu điểm tốt hơn thì lưu nước đó. Bằng điểm thì giữ nước trước.
#    284, 290   Chốt vòng đã hoàn thành, rồi trả nước đi cùng số liệu tìm kiếm.
#    287–288    Hết giờ hoặc bị hủy thì bỏ vòng dở. Nếu chưa xong vòng đầu,
#               dùng nước dự phòng đã lưu ở dòng 249.
