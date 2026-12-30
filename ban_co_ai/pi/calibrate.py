"""Hiệu chuẩn 64 Hall và 64 LED; UART/keepalive vẫn chạy khi nhập bàn phím."""
import argparse
import json
from pathlib import Path
import queue
import time
import chess
from serial_link import SerialLink
from protocol import validate_map


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["sensors","leds"])
    parser.add_argument("--config",default=str(Path(__file__).with_name("config.json")))
    parser.add_argument("--port")
    args=parser.parse_args()
    path=Path(args.config)
    cfg=json.loads(path.read_text(encoding="utf8"))
    link=SerialLink(args.port or cfg["port"],cfg["baud"],list(range(64)),list(range(64)))
    link.start()

    def clear_events():
        while True:
            try: link.events.get_nowait()
            except queue.Empty: return

    def wait_mask(expected=None):
        clear_events()
        start=time.monotonic()
        while time.monotonic()-start<60:
            try: kind,value=link.events.get(timeout=.2)
            except queue.Empty: continue
            if kind!="report" or value.unstable or time.monotonic()-value.received_at>.5: continue
            mask=value.occupied
            if expected is None and mask.bit_count()==1: return mask
            if expected is not None and mask==expected: return mask
        raise TimeoutError("Hall chưa ổn định/không đúng yêu cầu trong 60 giây")

    try:
        mapping=[-1]*64
        if args.mode=="sensors":
            input("Dọn hết quân/nam châm khỏi bàn, Enter: ")
            wait_mask(0)
            for logical in range(64):
                input(f"Đặt đúng MỘT nam châm tại {chess.square_name(logical)}, Enter: ")
                raw=wait_mask().bit_length()-1
                if mapping[raw]!=-1: raise ValueError("Ô điện đã dùng: kiểm tra dây/mapping")
                mapping[raw]=logical
                input("Nhấc nam châm khỏi bàn, Enter: ")
                wait_mask(0)
            cfg["sensor_map"]=mapping
        else:
            print("Chờ UART khởi động...")
            wait_mask(0)
            for raw in range(64):
                clear_events()
                link.set_leds(1<<raw,0)
                time.sleep(.35)
                answer=input(f"LED số {raw} sáng tại ô nào (a1..h8)? ").strip().lower()
                logical=chess.parse_square(answer)
                if mapping[logical]!=-1: raise ValueError("Ô đã được gán LED")
                mapping[logical]=raw
            cfg["led_map"]=mapping
        validate_map(mapping)
        path.with_suffix(".backup.json").write_bytes(path.read_bytes())
        temporary=path.with_suffix(".tmp")
        temporary.write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
        temporary.replace(path)
        print("Đã lưu mapping; mở app.py để kiểm tra vị trí.")
    finally:
        link.set_leds(0,0)
        time.sleep(.25)
        link.close();link.join(timeout=.5)

if __name__=="__main__": main()
