import time
import chess
import pytest
from ai import Engine
from game import Game, occupied, after_mask
from protocol import SensorReport, LineBuffer, crc16, decode, encode, parse_report, validate_map

def report(game, mask, now=1.0, unstable=0):
    game.receive(SensorReport(int(now*10), mask,unstable,mask,now))
    game.tick(now)

def ready(board=None,human=True):
    game=Game(human_color=human,settle=0,board=board)
    report(game,occupied(game.board),0)
    assert game.synced
    return game

def test_crc_known_vector():
    assert crc16(b"123456789")==0x29b1

def test_protocol_fragment_noise_and_corruption():
    buffer=LineBuffer()
    data=encode("S,123,0000000000000001,0000000000000002,0000000000000003")
    assert buffer.feed(b"noise"+data[:12])==[]
    lines=buffer.feed(data[12:]+b"broken\n"+encode("A,12"))
    assert len(lines)==2
    assert decode(lines[0])[1]=="123"
    bad=data.replace(b"123",b"124")
    with pytest.raises(ValueError): decode(bad)
    with pytest.raises(ValueError): decode(encode("S,1,1,2,3"))
    with pytest.raises(ValueError): validate_map([0]*64)

def test_default_sensor_orientation():
    mapping=[row*8+col for col in range(8) for row in range(8)]
    validate_map(mapping)
    item=parse_report(["S","0","0000000000000002","0000000000000000","0000000000000002"],mapping,1)
    assert item.occupied==1<<chess.A2

def test_initial_international_position():
    game=ready()
    assert game.board.piece_at(chess.D1)==chess.Piece(chess.QUEEN,chess.WHITE)
    assert game.board.piece_at(chess.E8)==chess.Piece(chess.KING,chess.BLACK)
    assert occupied(game.board).bit_count()==32
    assert game.board.fen()==chess.STARTING_FEN

def test_quiet_move_and_illegal_move():
    game=ready()
    base=occupied(game.board)
    report(game,base&~(1<<chess.E2),1)
    assert game.board.turn==chess.WHITE
    report(game,(base&~(1<<chess.E2))|(1<<chess.E5),2)
    assert game.red
    assert not game.board.move_stack
    report(game,base,3)
    report(game,base&~(1<<chess.E2),4)
    report(game,(base&~(1<<chess.E2))|(1<<chess.E4),5)
    assert game.board.peek().uci()=="e2e4"

def test_cannot_move_opponents_piece():
    game=ready()
    base=occupied(game.board)
    report(game,(base&~(1<<chess.E7))|(1<<chess.E5),1)
    assert not game.board.move_stack
    assert game.red

def test_capture_ambiguous_requires_selection():
    board=chess.Board("4k3/8/8/3p1p2/4P3/8/8/4K3 w - - 0 1")
    game=ready(board)
    report(game,occupied(board)&~(1<<chess.E4),1)
    assert set(m.uci() for m in game.candidates)=={"e4d5","e4f5"}
    assert game.board.fen()==board.fen()
    assert game.confirm("e4d5",1)
    assert game.board.piece_at(chess.D5)==chess.Piece(chess.PAWN,chess.WHITE)

def test_capture_with_observed_empty_target_auto_accepts():
    board=chess.Board("4k3/8/8/3p1p2/4P3/8/8/4K3 w - - 0 1")
    game=ready(board)
    base=occupied(board)
    report(game,base&~(1<<chess.D5),1)
    report(game,base&~(1<<chess.D5)&~(1<<chess.E4),2)
    report(game,base&~(1<<chess.E4),3)
    assert game.board.peek().uci()=="e4d5"

def test_uncertain_sensor_does_not_commit():
    game=ready()
    base=occupied(game.board)
    report(game,base&~(1<<chess.E2),1)
    result=(base&~(1<<chess.E2))|(1<<chess.E4)
    report(game,result,2,1<<chess.E4)
    assert not game.board.move_stack
    report(game,result,3)
    assert game.board.peek().uci()=="e2e4"

def test_castling_waits_for_rook():
    board=chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    game=ready(board)
    base=occupied(board)
    report(game,base&~(1<<chess.E1),1)
    report(game,(base&~(1<<chess.E1))|(1<<chess.G1),2)
    assert not game.board.move_stack
    report(game,after_mask(board,chess.Move.from_uci("e1g1")),3)
    assert game.board.peek().uci()=="e1g1"
    assert game.board.piece_type_at(chess.F1)==chess.ROOK

def test_en_passant():
    board=chess.Board()
    for uci in ["e2e4","a7a6","e4e5","d7d5"]: board.push_uci(uci)
    game=ready(board)
    base=occupied(board)
    report(game,base&~(1<<chess.E5),1)
    target=after_mask(board,chess.Move.from_uci("e5d6"))
    report(game,target,2)
    assert game.board.peek().uci()=="e5d6"
    assert game.board.piece_at(chess.D5) is None

@pytest.mark.parametrize("piece",[chess.QUEEN,chess.ROOK,chess.BISHOP,chess.KNIGHT])
def test_promotion_choice(piece):
    board=chess.Board("7k/P7/8/8/8/8/8/7K w - - 0 1")
    game=ready(board)
    game.promote_to=piece
    report(game,occupied(board)&~(1<<chess.A7),1)
    report(game,(occupied(board)&~(1<<chess.A7))|(1<<chess.A8),2)
    assert game.board.piece_type_at(chess.A8)==piece

def test_ai_move_not_committed_until_physically_done():
    board=chess.Board();board.push_uci("e2e4")
    game=ready(board)
    game.set_ai("e7e5")
    assert game.board.fen()==board.fen()
    base=occupied(board)
    report(game,base&~(1<<chess.E7),1)
    report(game,(base&~(1<<chess.E7))|(1<<chess.E6),2)
    assert game.pending_ai is not None
    assert game.red
    report(game,(base&~(1<<chess.E7))|(1<<chess.E5),3)
    assert game.board.peek().uci()=="e7e5"
    assert game.pending_ai is None

def test_link_gap_requires_restoring_logical_board():
    game=ready();base=occupied(game.board)
    report(game,base&~(1<<chess.E2),1)
    game.disconnect()
    result=(base&~(1<<chess.E2))|(1<<chess.E4)
    report(game,result,2)
    assert not game.synced and not game.board.move_stack
    report(game,base,3)
    assert game.synced

def test_stale_confirmation_rejected():
    board=chess.Board("4k3/8/8/3p1p2/4P3/8/8/4K3 w - - 0 1")
    game=ready(board)
    report(game,occupied(board)&~(1<<chess.E4),1)
    assert not game.confirm("e4d5",3)

def test_settle_interval_prevents_early_commit():
    game=Game(settle=.65)
    base=occupied(game.board)
    report(game,base,0)
    game.tick(.7);assert game.synced
    report(game,base&~(1<<chess.E2),1)
    report(game,(base&~(1<<chess.E2))|(1<<chess.E4),1.1)
    game.tick(1.6);assert not game.board.move_stack
    game.tick(1.8);assert game.board.peek().uci()=="e2e4"

def test_save_restore_pending_and_history(tmp_path):
    path=tmp_path/"van.json"
    game=ready();game.state_path=path
    base=occupied(game.board)
    report(game,base&~(1<<chess.E2),1)
    report(game,(base&~(1<<chess.E2))|(1<<chess.E4),2)
    game.set_ai("e7e5")
    restored=Game.load(path,0)
    assert restored.board.move_stack==game.board.move_stack
    assert restored.pending_ai.uci()=="e7e5"
    assert not restored.synced
    restored.export_pgn(tmp_path/"van.pgn")
    assert "e4" in (tmp_path/"van.pgn").read_text()

def test_minimax_alpha_beta_same_answer_and_score():
    board=chess.Board("4k3/8/8/3q4/4Q3/8/8/4K3 w - - 0 1")
    # [KLTN-18] Gọi Engine.search() trong kiểm thử để đối chiếu ở độ sâu 2 khi bật cắt tỉa Alpha-Beta.
    a=Engine(10,True).search(board,2)
    # [KLTN-18] Gọi Engine.search() trong kiểm thử để dùng cùng thế cờ và độ sâu 2 khi tắt cắt tỉa.
    b=Engine(10,False).search(board,2)
    assert a.depth==b.depth==2
    assert a.score==b.score
    assert a.move==b.move=="e4d5"
    assert a.nodes<=b.nodes

def test_ai_checkmate_and_search_keeps_board():
    board=chess.Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
    before=board.fen()
    # [KLTN-18] Gọi Engine.search() trong kiểm thử để kiểm tra nước chiếu hết và việc giữ nguyên bàn đầu vào.
    result=Engine(1).search(board,2)
    assert board.fen()==before
    board.push_uci(result.move)
    assert board.is_checkmate()

def test_ai_timeout_returns_legal_move():
    board=chess.Board()
    start=time.monotonic()
    # [KLTN-18] Gọi Engine.search() trong kiểm thử để kiểm tra nước trả về hợp lệ với thời lượng tìm ngắn.
    result=Engine(.05).search(board,6)
    assert chess.Move.from_uci(result.move) in board.legal_moves
    assert time.monotonic()-start<.6
