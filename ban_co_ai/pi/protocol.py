"""UART ASCII, CRC16-CCITT-FALSE; bit 0..63 là chỉ số điện, chưa xoay bàn."""
from dataclasses import dataclass
import re

MASK64 = (1 << 64) - 1
# //CRC kiểm tra lỗi UART============================================================CRC=======================================================================
def crc16(data: bytes) -> int:
    crc = 0xffff
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ (0x1021 if crc & 0x8000 else 0)) & 0xffff
    return crc

def encode(body: str) -> bytes:
    data = body.encode("ascii")
    return b"@" + data + f"*{crc16(data):04X}\n".encode("ascii")

def decode(line: bytes) -> list[str]:
    line = line.rstrip(b"\r\n")
    if len(line) > 150 or not line.startswith(b"@") or line.count(b"*") != 1:
        raise ValueError("Sai khung UART")
    body, checksum = line[1:].split(b"*")
    if not re.fullmatch(rb"[0-9A-Fa-f]{4}", checksum) or crc16(body) != int(checksum, 16):
        raise ValueError("Sai CRC UART")
    fields = body.decode("ascii").split(",")
    expected = {"S": 5, "L": 4, "A": 2, "P": 2, "B": 2}
    if fields[0] not in expected or len(fields) != expected[fields[0]]:
        raise ValueError("Sai loại hoặc độ dài UART")
    if not re.fullmatch(r"[0-9]{1,10}", fields[1]) or int(fields[1]) > 0xffffffff:
        raise ValueError("Sai số thứ tự")
    if fields[0] in ("S", "L"):
        for value in fields[2:]:
            if not re.fullmatch(r"[0-9A-Fa-f]{16}", value):
                raise ValueError("Sai mặt nạ 64 bit")
    return fields

class LineBuffer:
    def __init__(self):
        self.buffer = bytearray()
    def feed(self, data: bytes) -> list[bytes]:
        result = []
        for byte in data:
            if byte == ord("@"):
                self.buffer.clear()
            if not self.buffer and byte != ord("@"):
                continue
            self.buffer.append(byte)
            if byte == 10:
                result.append(bytes(self.buffer))
                self.buffer.clear()
            elif len(self.buffer) > 150:
                self.buffer.clear()
        return result

def validate_map(mapping):
    if len(mapping) != 64 or any(type(x) is not int for x in mapping) or sorted(mapping) != list(range(64)):
        raise ValueError("Mapping phải chứa đủ 0..63, không trùng")

def map_mask(mask: int, mapping: list[int]) -> int:
    return sum(1 << mapping[i] for i in range(64) if mask & (1 << i))

@dataclass(frozen=True)
class SensorReport:
    sequence: int
    occupied: int
    unstable: int
    raw: int
    received_at: float

def parse_report(fields, mapping, now):
    if fields[0] != "S":
        raise ValueError("Không phải báo cáo Hall")
    return SensorReport(int(fields[1]), *(map_mask(int(x, 16), mapping) for x in fields[2:]), now)
