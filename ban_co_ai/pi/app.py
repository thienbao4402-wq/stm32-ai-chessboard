"""Bàn cờ ảo chơi bằng chuột; --hardware kết nối STM32, --demo mô phỏng Hall."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import queue
import threading
import math
import time
import chess
import pygame
from ai import Engine
from game import Game, occupied, affected_squares
from protocol import SensorReport, validate_map
from serial_link import SerialLink
from virtual_game import VirtualGame
from chess_clock import clock_text
from game_setup import GameSetup

SYMBOLS = {"K":"♔","Q":"♕","R":"♖","B":"♗","N":"♘","P":"♙","k":"♚","q":"♛","r":"♜","b":"♝","n":"♞","p":"♟"}

def load_config(path):
    # CẤU HÌNH VÁN CỜ · Chỉnh các giá trị trong config.json rồi mở lại ứng dụng.
    # ai_depth (1-8) là số nửa nước tối đa. ai_seconds (0,05-30) là số giây cho một lần tìm.
    # alpha_beta bật/tắt cắt tỉa. clock_minutes là tổng số phút mỗi bên trong ván mới.
    cfg = json.loads(Path(path).read_text(encoding="utf8"))
    validate_map(cfg["sensor_map"])
    validate_map(cfg["led_map"])
    # [KLTN-14] [KLTN-15] Chấp nhận 1 ≤ ai_depth ≤ 8 nửa nước và 0,05 ≤ ai_seconds ≤ 30 giây cho một lượt AI.
    if cfg["human_color"] not in ("white","black") or not 1 <= cfg["ai_depth"] <= 8 or not 0.05 <= cfg["ai_seconds"] <= 30 or not 0 <= cfg["move_settle_seconds"] <= 5:
        raise ValueError("Cấu hình AI/thời gian/màu không hợp lệ")
    minutes = cfg.setdefault("clock_minutes", 10)
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not math.isfinite(minutes) or not 0 < minutes <= 180:
        raise ValueError("Thời gian mỗi bên phải lớn hơn 0 và không quá 180 phút")
    return cfg

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(Path(__file__).with_name("config.json")))
    parser.add_argument("--port")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--demo", action="store_true", help="Mô phỏng cảm biến Hall")
    modes.add_argument("--virtual", action="store_true", help="Chơi bằng chuột với AI (mặc định)")
    modes.add_argument("--hardware", action="store_true", help="Kết nối bàn vật lý STM32")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--new", action="store_true", help="Chọn thiết lập cho ván mới")
    parser.add_argument("--human-color", choices=("white", "black"), help="Màu quân cho ván mới")
    parser.add_argument("--minutes", type=float, help="Tổng phút mỗi bên cho ván mới")
    parser.add_argument("--skip-setup", action="store_true", help="Bỏ menu: khôi phục ván hoặc bắt đầu theo cấu hình")
    parser.add_argument("--frames", type=int, default=0, help="Giới hạn frame cho kiểm tra giao diện")
    parser.add_argument("--screenshot", help="Lưu màn hình cuối cho kiểm tra giao diện")
    args = parser.parse_args()
    virtual = args.virtual or not (args.demo or args.hardware or args.port)
    game_class = VirtualGame if virtual else Game
    # [KLTN-14] [KLTN-15] Đọc cấu hình. Mặc định dùng config.json cạnh app.py, có thể chỉ định tệp khác bằng --config.
    cfg = load_config(args.config)
    minutes = args.minutes if args.minutes is not None else cfg["clock_minutes"]
    if not math.isfinite(minutes) or not 0 < minutes <= 180:
        parser.error("--minutes phải lớn hơn 0 và không quá 180 phút")
    human_color = (args.human_color or cfg["human_color"]) == "white"
    state_path = Path(args.config).resolve().parent / cfg["state_file"]
    if virtual:
        state_path = state_path.with_name(state_path.stem + "_virtual" + state_path.suffix)
    load_warning = ""
    can_resume = False
    game = game_class(human_color, cfg["move_settle_seconds"])
    if state_path.exists():
        try:
            game = game_class.load(state_path, cfg["move_settle_seconds"])
            can_resume = True
        except (OSError, ValueError, KeyError, TypeError) as error:
            load_warning = f"Không đọc được ván cũ: {error}"
    setup = GameSetup(human_color, minutes, can_resume)
    if args.skip_setup:
        if args.new or not can_resume:
            if not load_warning or args.new:
                game = game_class(human_color, cfg["move_settle_seconds"], state_path, clock_seconds=minutes*60)
                game.safe_save()
                load_warning = ""
        if not load_warning:
            setup = None
    link = None
    if not args.demo and not virtual:
        link = SerialLink(args.port or cfg["port"], cfg["baud"], cfg["sensor_map"], cfg["led_map"])
        link.start()
    demo_mask = occupied(game.board)
    pygame.init()
    pygame.display.set_caption("Bàn cờ vua AI — Chọn màu quân & đồng hồ thi đấu")
    fullscreen = args.fullscreen
    screen = pygame.display.set_mode((1180,800), pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE)
    frame_clock = pygame.time.Clock()
    executor = ThreadPoolExecutor(max_workers=1)
    future = future_game = future_revision = cancel_event = None
    ai_info = ai_error = ""
    flipped = game.human_color == chess.BLACK
    selected = None
    frames = 0
    last_save = time.monotonic()
    running = True
    font_path = pygame.font.match_font("dejavusans,segoeui,arial")
    piece_font_path = pygame.font.match_font("dejavusans,segoeuisymbol,segoeui")
    fonts = {}

    def font(size, piece=False):
        key = (size, piece)
        if key not in fonts:
            fonts[key] = pygame.font.Font(piece_font_path if piece else font_path, size)
        return fonts[key]

    def text(value,x,y,size=19,color=(230,235,240)):
        screen.blit(font(size).render(value,True,color),(x,y))

    def wrap(value,x,y,width,size=19,max_lines=3):
        line = ""
        lines = []
        for word in value.split():
            trial = (line+" "+word).strip()
            if font(size).size(trial)[0] > width and line:
                lines.append(line); line = word
            else: line = trial
        if line: lines.append(line)
        for i, line in enumerate(lines[:max_lines]):
            if i == max_lines-1 and len(lines) > max_lines: line += "…"
            text(line,x,y,size); y += size+6
        return y

    def cancel_search():
        if cancel_event is not None:
            cancel_event.set()
        game.revision += 1

    def open_setup():
        nonlocal setup, selected
        game.pause_clock()
        cancel_search()
        game.safe_save()
        selected = None
        setup = GameSetup(game.human_color,
                          game.clock.initial_seconds/60 if game.clock else minutes,
                          game.state_path is not None)
        if not virtual:
            game.synced = False
            game.report = None
            game.stable_since = None
            game.emptied = 0
            game.candidates = []
        if link: link.set_leds(0, 0)

    def start_game():
        nonlocal game, setup, demo_mask, selected, ai_info, ai_error, load_warning, flipped
        cancel_search()
        game = game_class(setup.human_color, cfg["move_settle_seconds"], state_path,
                          clock_seconds=setup.minutes*60)
        flipped = not game.human_color
        demo_mask = occupied(game.board)
        selected = None
        ai_info = ai_error = load_warning = ""
        game.safe_save()
        setup = None

    def confirm_choice(now):
        choices = [m.uci() for m in game.candidates]
        choice = selected if selected in choices else (choices[0] if len(choices) == 1 else None)
        if choice: game.confirm(choice, now)

    def setup_action(action):
        nonlocal setup, running
        if action == "start": start_game()
        elif action == "back":
            if setup.can_resume: setup = None
            else: running = False

    try:
        while running:
            now = time.monotonic()
            if setup is None and not ai_error:
                if virtual: game.tick(now)
                game.sync_clock(game.connected and game.synced, now)
            else:
                game.pause_clock(now)
            width,height = screen.get_size()
            cell = max(30,min((height-100)//8,(width-340)//8))
            bx,by = 40,48
            board_rect = pygame.Rect(bx,by,8*cell,8*cell)
            side_x = bx+8*cell+35
            side_width = max(160,width-side_x-20)
            confirm_rect = pygame.Rect(side_x,height-170,side_width,42)
            new_rect = pygame.Rect(side_x,height-115,side_width,38)
            exit_rect = pygame.Rect(side_x,height-65,side_width,42)
            promotion_y = 264 if height < 650 else 290
            promotion_rect = pygame.Rect(side_x,promotion_y,side_width,24)
            compact_candidates = height < 650 and bool(game.candidates)
            candidate_y = 250 if compact_candidates else promotion_y+30
            candidate_slots = max(0, (confirm_rect.top-candidate_y-8)//31)
            more_candidates = len(game.candidates) > candidate_slots > 0
            previous_rect = pygame.Rect(side_x+side_width-72,candidate_y,32,28)
            next_rect = pygame.Rect(side_x+side_width-34,candidate_y,32,28)

            def cycle_candidate(step):
                nonlocal selected
                choices = [m.uci() for m in game.candidates]
                if choices:
                    i = choices.index(selected) if selected in choices else 0
                    selected = choices[(i+step) % len(choices)]

            def candidates_layout():
                # Selected candidate stays visible even when there are more than fit.
                choices = [m.uci() for m in game.candidates]
                page = choices.index(selected)//max(1,candidate_slots) if selected in choices else 0
                start = page*max(1,candidate_slots)
                return [(pygame.Rect(side_x,candidate_y+i*31,side_width-(78 if more_candidates else 0),28),uci)
                        for i,uci in enumerate(choices[start:start+candidate_slots])]

            candidate_rects = candidates_layout()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                    break
                if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                    fullscreen = not fullscreen
                    screen = pygame.display.set_mode((1180,800),pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE)
                    continue
                pos = None
                if event.type == pygame.FINGERDOWN:
                    pos = (event.x*width,event.y*height)
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not getattr(event,"touch",False):
                    pos = event.pos
                if setup is not None:
                    if pos is not None: setup_action(setup.click(pos, screen.get_size()))
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_ESCAPE: setup_action("back")
                        elif event.key == pygame.K_RETURN: setup_action("start")
                    continue
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE: running = False; break
                    elif event.key == pygame.K_F2: open_setup()
                    elif event.key == pygame.K_f: flipped = not flipped
                    elif event.key in (pygame.K_q,pygame.K_r,pygame.K_b,pygame.K_n):
                        game.promote_to = {pygame.K_q:chess.QUEEN,pygame.K_r:chess.ROOK,pygame.K_b:chess.BISHOP,pygame.K_n:chess.KNIGHT}[event.key]
                    elif event.key == pygame.K_d: game.claim_draw()
                    elif event.key == pygame.K_s:
                        try: game.export_pgn(state_path.with_suffix(".pgn"))
                        except OSError as error: game.save_error = str(error)
                    elif event.key == pygame.K_RETURN: confirm_choice(now)
                    elif event.key in (pygame.K_UP, pygame.K_DOWN) and game.candidates:
                        cycle_candidate(1 if event.key == pygame.K_DOWN else -1)
                elif pos is not None:
                    if exit_rect.collidepoint(pos): running = False; break
                    elif new_rect.collidepoint(pos): open_setup()
                    elif ai_error: continue
                    elif confirm_rect.collidepoint(pos): confirm_choice(now)
                    elif more_candidates and previous_rect.collidepoint(pos): cycle_candidate(-1)
                    elif more_candidates and next_rect.collidepoint(pos): cycle_candidate(1)
                    elif not compact_candidates and promotion_rect.collidepoint(pos):
                        pieces = (chess.QUEEN,chess.ROOK,chess.BISHOP,chess.KNIGHT)
                        game.promote_to = pieces[(pieces.index(game.promote_to)+1)%4]
                    elif (args.demo or virtual) and board_rect.collidepoint(pos) and not load_warning:
                        col = (pos[0]-bx)//cell
                        row = (pos[1]-by)//cell
                        square = chess.square(int(7-col if flipped else col),int(row if flipped else 7-row))
                        if virtual: game.click_square(square)
                        else: demo_mask ^= 1 << square
                    else:
                        for rect,uci in candidate_rects:
                            if rect.collidepoint(pos): selected = uci
            if not running:
                game.pause_clock()
            if args.demo and setup is None:
                game.receive(SensorReport(frames,demo_mask,0,demo_mask,time.monotonic()))
            elif link:
                while True:
                    try: kind,value = link.events.get_nowait()
                    except queue.Empty: break
                    if setup is not None: continue
                    if kind == "report": game.receive(value)
                    else:
                        if game.connected: cancel_search()
                        game.disconnect(value)
                if game.connected and game.report and time.monotonic()-game.report.received_at > cfg["link_timeout_seconds"]:
                    cancel_search()
                    game.disconnect("Mất heartbeat Hall: đồng hồ đã tạm dừng.")
            active = running and setup is None and not load_warning and not ai_error
            if active:
                game.tick(time.monotonic())
            game.sync_clock(active and game.synced and game.connected)
            if game.ended and cancel_event is not None: cancel_event.set()
            if future and future.done():
                valid = (active and future_game is game and future_revision == game.revision
                         and game.connected and game.synced and not game.ended)
                try:
                    # [KLTN-17] [KLTN-18] Nhận SearchResult khi tác vụ search() đã xong. Lệnh này không khởi chạy lượt tìm mới.
                    result = future.result()
                    if valid and game.board.turn != game.human_color:
                        if result.move:
                            # [KLTN-17] Chuyển nước UCI cho ván hiện tại sau khi kiểm tra kết quả còn hợp lệ.
                            if game.set_ai(result.move):
                                # HIỂN THỊ KẾT QUẢ AI · Độ sâu hoàn thành, tổng nút và số giây tìm nước thực tế.
                                ai_info = f"AI: sâu {result.depth} | {result.nodes} nút | {result.seconds:.2f}s"
                        else:
                            ai_error = "AI không có nước đi. Mở Ván mới để thử lại."
                except Exception as error:
                    if valid: ai_error = f"Lỗi AI: {error}. Đồng hồ tạm dừng."
                future = future_game = None
            if ai_error:
                game.pause_clock()
                game.status = ai_error
            # [KLTN-18] Chỉ xét khởi chạy AI khi tới lượt máy, bàn sẵn sàng và không còn tác vụ tìm nước.
            # Nếu có thể yêu cầu hòa, ứng dụng xử lý hòa trước khi gửi yêu cầu tìm nước.
            if active and not ai_error and game.synced and game.connected and not game.ended and game.pending_ai is None and game.board.turn != game.human_color and future is None:
                if game.board.can_claim_draw():
                    game.claim_draw()
                else:
                    # THỜI GIAN AI TÌM MỘT NƯỚC · Lấy giới hạn ai_seconds từ config.json.
                    # Nếu gần hết giờ thi đấu, dành lại 0,05 giây và chỉ tìm khi còn ít nhất 0,02 giây.
                    # [KLTN-15] B = budget ban đầu bằng ai_seconds cho một nước. Tệp config.json hiện đặt 2,0 giây.
                    budget = cfg["ai_seconds"]
                    if game.clock:
                        # [KLTN-15] Có đồng hồ thi đấu thì B = min(ai_seconds, R − 0,05), R là số giây còn lại của bên đến lượt.
                        budget = min(budget, game.clock.remaining[game.board.turn]-.05)
                    # [KLTN-15] Chỉ gửi yêu cầu tìm nước nếu B ≥ 0,02 giây.
                    if budget >= .02:
                        future_game, future_revision = game, game.revision
                        cancel_event = threading.Event()
                        # ĐỘ SÂU MINIMAX · Gửi bản sao thế cờ và lịch sử cho Engine.search() trong ai.py.
                        # ai_depth giới hạn độ sâu chính. alpha_beta quyết định có cắt tỉa hay không.
                        # [KLTN-18] [KLTN-14] [KLTN-15] Khởi chạy AI trong ván. executor.submit giao Engine.search cho luồng nền,
                        # truyền bản sao bàn cờ có lịch sử và max_depth = ai_depth. Engine nhận B, cờ alpha_beta và tín hiệu hủy.
                        future = executor.submit(Engine(budget,cfg["alpha_beta"],cancel_event).search,
                                                 game.board.copy(stack=True),cfg["ai_depth"])
            if time.monotonic()-last_save >= 1:
                game.safe_save()
                last_save = time.monotonic()
            # ========== ĐIỀU KHIỂN LED TRÊN BÀN THẬT ==========
            # Vàng chỉ các ô đích hợp lệ khi nhấc quân. Ô báo lỗi màu đỏ được ưu tiên.
            yellow = 0 if virtual or setup is not None else game.legal_hint_mask() & ~game.red
            if link:
                detected = 0
                if game.connected and game.report:
                    detected = game.report.occupied & ~game.report.unstable
                green = detected  # Xanh lá báo các ô có quân ổn định.
                if game.connected and game.pending_ai:
                    # Khi AI đã chọn nước, xanh lá chỉ các ô cần chuyển quân theo nước đó.
                    green = affected_squares(game.board, game.pending_ai)
                # Gửi hai mặt nạ 64 bit về STM32F411. Cùng bật xanh lá và đỏ ở một ô sẽ tạo màu vàng.
                # Mở menu thì tắt LED. Màu phát ra được quy định trong start_led_frame() của chess_io.c.
                link.set_leds(0,0) if setup is not None else link.set_leds((green & ~game.red) | yellow, game.red | yellow)
            candidate_rects = candidates_layout()
            display_board = game.board
            if not virtual and game.pending_ai:
                display_board = game.board.copy(stack=False)
                display_board.push(game.pending_ai)
            screen.fill((20,27,37))
            text("BÀN CỜ VUA AI",40,12,23)
            for row in range(8):
                for col in range(8):
                    square = chess.square(7-col if flipped else col,row if flipped else 7-row)
                    rect = pygame.Rect(bx+col*cell,by+row*cell,cell,cell)
                    base = (224,216,191) if (row+col)%2==0 else (111,133,119)
                    pygame.draw.rect(screen,base,rect)
                    # ========== HIỂN THỊ MÀU TRÊN MÀN HDMI ==========
                    # Ba viền RGB bên dưới lần lượt là xanh lá, đỏ và vàng. Đổi ở đây chỉ ảnh hưởng màn hình.
                    if game.green & (1<<square): pygame.draw.rect(screen,(35,200,92),rect, max(3,cell//14))
                    if game.red & (1<<square): pygame.draw.rect(screen,(245,65,65),rect, max(3,cell//12))  
                    if yellow & (1 << square):
                        pygame.draw.rect(screen,(255,215,0),rect,max(3,cell//12))
                    if virtual and game.selected_square is not None:
                        if square == game.selected_square:
                            pygame.draw.rect(screen,(45,115,245),rect,max(3,cell//12))
                        if any(m.from_square == game.selected_square and m.to_square == square for m in game.board.legal_moves):
                            if game.board.piece_at(square):
                                pygame.draw.circle(screen,(35,165,85),rect.center,int(cell*.43),3)
                            else:
                                pygame.draw.circle(screen,(35,165,85),rect.center,max(5,cell//10))
                    if game.report and game.report.unstable & (1<<square):
                        pygame.draw.circle(screen,(255,180,30),(rect.right-10,rect.top+10),5)
                    piece = display_board.piece_at(square)
                    if piece:
                        glyph = SYMBOLS[piece.symbol()]
                        pf = font(int(cell*0.74), piece=True)
                        fg = (250,250,247) if piece.color else (22,28,35)
                        outline = pf.render(glyph,True,(20,25,30) if piece.color else (225,229,220))
                        render = pf.render(glyph,True,fg)
                        pos = render.get_rect(center=rect.center)
                        for dx,dy in ((-1,0),(1,0),(0,-1),(0,1)):
                            screen.blit(outline,(pos.x+dx,pos.y+dy))
                        screen.blit(render,pos)
                    if args.demo and game.report and bool(game.report.occupied & (1<<square)) != bool(occupied(game.board) & (1<<square)):
                        pygame.draw.circle(screen,(40,95,235),rect.center,max(4,cell//12),2)
            for i in range(8):
                text(str(i+1 if flipped else 8-i),bx-22,by+i*cell+cell//3,18)
                text(chr(ord('h')-i if flipped else ord('a')+i),bx+i*cell+cell//2,by+8*cell+8,18)
            text("ĐẤU VỚI AI" if virtual else ("MÔ PHỎNG HALL" if args.demo else "BÀN CỜ STM32"),side_x,48,22)
            text("Bạn: " + ("Trắng" if game.human_color else "Đen") + " · AI: " + ("Đen" if game.human_color else "Trắng"),side_x,78,17,(170,187,205))
            gap = 8
            card_w = (side_width-gap)//2
            for i, side in enumerate((chess.WHITE,chess.BLACK)):
                rect = pygame.Rect(side_x+i*(card_w+gap),104,card_w,76)
                active_side = bool(game.clock and game.clock.active == side and game.clock.active is not None)
                pygame.draw.rect(screen,(38,92,72) if active_side else (40,51,66),rect,border_radius=7)
                if active_side: pygame.draw.rect(screen,(90,225,160),rect,2,border_radius=7)
                text(("TRẮNG" if side else "ĐEN") + (" · Bạn" if side==game.human_color else " · AI"),rect.x+9,rect.y+6,15)
                value = clock_text(game.clock.remaining[side]) if game.clock else "--:--"
                low = game.clock and game.clock.remaining[side] <= 30
                text(value,rect.x+9,rect.y+28,30,(255,115,105) if low else (242,246,250))
            if game.ended:
                turn_label = "KẾT THÚC · " + game.result
            elif game.pending_ai: turn_label = "Chờ chuyển quân AI · Dừng giờ"
            elif game.clock and game.clock.active is None: turn_label = "Đồng hồ tạm dừng · Chờ đồng bộ"
            elif game.clock is None: turn_label = "Ván cũ không có đồng hồ"
            else: turn_label = ("Trắng" if game.board.turn else "Đen") + " đang đi · Đồng hồ chạy"
            text(turn_label,side_x,190,17,(110,220,166))
            wrap(game.status,side_x,219,side_width,17,1 if compact_candidates else (2 if height < 650 else 3))
            if not compact_candidates:
                text("Phong cấp: " + chess.piece_symbol(game.promote_to).upper()+" · Chạm để đổi",side_x,promotion_y,16)
            for rect,uci in candidate_rects:
                pygame.draw.rect(screen,(43,118,86) if selected==uci else (43,55,72),rect,border_radius=4)
                text(game.board.san(chess.Move.from_uci(uci)),rect.x+8,rect.y+2,17)
            history_y = candidate_y+len(candidate_rects)*31+12
            if history_y+75 < confirm_rect.top:
                text("Nước vừa nhận: "+(game.last_san or "—"),side_x,history_y,17)
                wrap(ai_info,side_x,history_y+28,side_width,15,2)
            if more_candidates:
                for rect, label in ((previous_rect,"‹"),(next_rect,"›")):
                    pygame.draw.rect(screen,(65,78,99),rect,border_radius=4)
                    text(label,rect.x+10,rect.y-1,23)
            pygame.draw.rect(screen,(36,137,91) if game.candidates else (45,57,71),confirm_rect,border_radius=6)
            text("CHỌN QUÂN → Ô ĐẾN" if virtual else "XÁC NHẬN / Enter",confirm_rect.x+12,confirm_rect.y+8,17)
            pygame.draw.rect(screen,(65,78,99),new_rect,border_radius=6)
            text("VÁN MỚI / TẠM DỪNG · F2",new_rect.x+12,new_rect.y+7,16)
            pygame.draw.rect(screen,(155,55,55),exit_rect,border_radius=6)
            text("THOÁT & LƯU",exit_rect.x+12,exit_rect.y+9,18)
            text("F: xoay | F11: toàn màn hình | S: PGN | D: nhận hòa | Esc: thoát",40,height-30,14)
            if game.save_error: wrap(game.save_error,40,height-58,8*cell,14,1)
            if setup is not None:
                setup.draw(screen,text)
                if load_warning: wrap(load_warning,40,height-54,width-80,14,2)
            pygame.display.flip()
            frames += 1
            if args.frames and frames >= args.frames: running = False
            frame_clock.tick(30)
        if args.screenshot: pygame.image.save(screen,args.screenshot)
    finally:
        game.pause_clock()
        if cancel_event is not None: cancel_event.set()
        if link:
            link.set_leds(0,0)
            time.sleep(0.1)
            link.close(); link.join(timeout=0.5)
        executor.shutdown(wait=True,cancel_futures=True)
        game.safe_save()
        pygame.quit()

if __name__ == "__main__":
    main()
# ============================================================
# [KLTN-19] VỊ TRÍ THAY ĐỔI ĐỘ SÂU VÀ THỜI GIAN AI
# ============================================================
#
# 1. FILE config.json - NƠI THAY ĐỔI GIÁ TRỊ
# ------------------------------------------------------------
# Dòng 5: "clock_minutes": 10
# Tổng thời gian thi đấu mặc định mỗi bên là 10 phút.
#
# Dòng 6: "ai_depth": 4
# Độ sâu tìm kiếm tối đa của thuật toán Minimax.
# Có thể thay đổi từ 1 đến 8.
#
# Dòng 7: "ai_seconds": 2.0
# Giới hạn thời gian AI suy nghĩ cho một nước đi.
# Có thể thay đổi từ 0.05 đến 30 giây.
#
# Dòng 8: "alpha_beta": true
# true  => Bật cắt tỉa Alpha-Beta.
# false => Tắt cắt tỉa Alpha-Beta.
#
# ============================================================
# 2. FILE app.py - NƠI ĐỌC VÀ TRUYỀN THÔNG SỐ
# ============================================================
#
# Dòng 22: def load_config(path)
# Định nghĩa hàm đọc cấu hình.
#
# Dòng 26: cfg = json.loads(...)
# Đọc dữ liệu từ file config.json.
#
# Dòng 30: Kiểm tra giới hạn thông số.
# 1 <= cfg["ai_depth"] <= 8
# 0.05 <= cfg["ai_seconds"] <= 30
# Muốn mở rộng phạm vi cho phép thì cần sửa tại đây.
#
# Dòng 56: cfg = load_config(args.config)
# Gọi hàm đọc cấu hình khi khởi động chương trình.
#
# Dòng 298: ai_info
# Hiển thị độ sâu hoàn thành, số nút đã duyệt
# và thời gian thực tế AI tìm nước đi.
#
# Dòng 316: budget = cfg["ai_seconds"]
# Lấy giới hạn thời gian suy nghĩ của AI từ cấu hình.
#
# Dòng 319: budget = min(budget, game.clock.remaining[game.board.turn]-.05)
# Giới hạn thời gian AI theo đồng hồ thi đấu còn lại.
# Dành lại 0.05 giây để hạn chế nguy cơ hết giờ.
#
# Dòng 321: if budget >= .02
# Chỉ khởi chạy AI khi còn ít nhất 0.02 giây.
#
# Dòng 328: Engine(budget,cfg["alpha_beta"],cancel_event)
# Truyền thời gian tìm kiếm và trạng thái bật/tắt Alpha-Beta.
#
# Dòng 329: cfg["ai_depth"]
# Truyền độ sâu tối đa vào hàm search() của file ai.py.
#
# ============================================================
# 3. FILE ai.py - NƠI THỰC HIỆN THUẬT TOÁN
# ============================================================
#
# Dòng 31: self.seconds = max(0.02, seconds)
# Thiết lập thời gian tìm kiếm tối thiểu là 0.02 giây.
#
# Dòng 99: time.monotonic() >= self.deadline
# Kiểm tra thời gian tìm kiếm đã hết hay chưa.
#
# Dòng 231: def search(self, board, max_depth=4)
# Định nghĩa hàm tìm kiếm nước đi tốt nhất.
# Giá trị 4 là mặc định khi không truyền độ sâu.
# Khi chơi, chương trình sử dụng ai_depth từ config.json.
#
# Dòng 236: self.deadline = start + self.seconds
# Thời điểm kết thúc = Thời điểm bắt đầu + Thời gian cho phép.
#
# Dòng 249: chosen, score, completed = moves[0], ...
# Lưu nước đi dự phòng nếu chưa hoàn thành độ sâu đầu tiên.
#
# Dòng 253: for depth in range(1, max_depth+1)
# Tìm kiếm sâu dần từ độ sâu 1 đến độ sâu tối đa.
#
# Dòng 284: chosen, score, completed = ...
# Lưu nước đi tốt nhất của độ sâu vừa hoàn thành.
#
# Dòng 287: except SearchTimeout
# Dừng tìm kiếm khi hết thời gian hoặc nhận yêu cầu hủy.
#
# Dòng 290: return SearchResult(...)
# Trả về nước đi, điểm đánh giá, độ sâu hoàn thành,
# tổng số nút đã duyệt và thời gian tìm kiếm thực tế.
#
# ============================================================
# LƯU Ý KHI HỘI ĐỒNG YÊU CẦU THAY ĐỔI THÔNG SỐ
# ============================================================
# Muốn thay đổi độ sâu     => config.json dòng 6.
# Muốn thay đổi thời gian  => config.json dòng 7.
# Muốn tắt Alpha-Beta      => config.json dòng 8.
# Muốn thay đổi đồng hồ    => config.json dòng 5.
# Muốn sửa giới hạn nhập   => app.py dòng 30.
#
# Sau khi thay đổi, lưu file và khởi động lại chương trình.
# ============================================================