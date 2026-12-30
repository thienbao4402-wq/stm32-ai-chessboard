"""I/O UART chạy luồng riêng; mất khung hoặc reconnect buộc đồng bộ lại."""
import queue
import threading
import time
import serial
from protocol import LineBuffer, decode, encode, map_mask, parse_report

class SerialLink(threading.Thread):
    def __init__(self, port, baud, sensor_map, led_map):
        super().__init__(daemon=True)
        self.port, self.baud = port, baud
        self.sensor_map, self.led_map = sensor_map, led_map
        self.events = queue.Queue(maxsize=256)
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.colors = (0,0)
        self.crc_errors = 0
        self.led_sequence = 0

    def publish(self, event):
        try:
            self.events.put_nowait(event)
        except queue.Full:
            while True:
                try: self.events.get_nowait()
                except queue.Empty: break
            self.events.put_nowait(("down", "Tràn hàng đợi UART: cần đồng bộ lại."))

    def set_leds(self, green, red):
        with self.lock:
            self.colors = (green,red)

    def close(self):
        self.stop_event.set()

    def run(self):
        while not self.stop_event.is_set():
            try:
                with serial.Serial(self.port, self.baud, timeout=0.03, write_timeout=0.2) as connection:
                    connection.reset_input_buffer()
                    self.publish(("down", "UART đã mở; chờ đồng bộ bàn cờ."))
                    buffer = LineBuffer()
                    last_seq = None
                    sent_colors = None
                    pending = None
                    last_send = 0.0
                    retries = 0
                    last_report = time.monotonic()
                    while not self.stop_event.is_set():
                        data = connection.read(min(max(connection.in_waiting,1),512))
                        now = time.monotonic()
                        for line in buffer.feed(data):
                            try: fields = decode(line)
                            except (ValueError, UnicodeError):
                                self.crc_errors += 1
                                self.publish(("down", "Khung UART hỏng: dừng và đồng bộ lại."))
                                continue
                            if fields[0] == "B":
                                last_seq = None
                                sent_colors = None
                                self.publish(("down", "STM32 vừa khởi động lại; đồng bộ bàn cờ."))
                            elif fields[0] == "S":
                                report = parse_report(fields, self.sensor_map, now)
                                if last_seq is not None:
                                    delta = (report.sequence-last_seq) & 0xffffffff
                                    if delta == 0: continue
                                    if delta != 1:
                                        self.publish(("down", "Thiếu khung Hall hoặc STM32 reset; đồng bộ lại."))
                                last_seq = report.sequence
                                last_report = now
                                self.publish(("report", report))
                            elif fields[0] == "A" and pending and int(fields[1]) == pending[0]:
                                pending = None
                                retries = 0
                        with self.lock: colors = self.colors
                        if pending is None and (colors != sent_colors or now-last_send > 0.8):
                            self.led_sequence = (self.led_sequence+1) & 0xffffffff
                            green = map_mask(colors[0], self.led_map)
                            red = map_mask(colors[1], self.led_map)
                            payload = encode(f"L,{self.led_sequence},{green:016X},{red:016X}")
                            pending = (self.led_sequence,payload)
                            sent_colors = colors
                            retries = 0
                            connection.write(payload)
                            last_send = now
                        elif pending and now-last_send > 0.2:
                            retries += 1
                            if retries > 8: raise serial.SerialException("STM32 không xác nhận lệnh LED")
                            connection.write(pending[1])
                            last_send = now
                        if now-last_report > 1.5:
                            raise serial.SerialException("Không nhận được heartbeat Hall")
            except (serial.SerialException, OSError) as error:
                self.publish(("down", f"Lỗi UART: {error}"))
                self.stop_event.wait(0.8)
