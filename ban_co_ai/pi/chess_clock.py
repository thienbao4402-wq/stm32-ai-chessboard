"""Monotonic countdown clocks. Saved games contain durations, never wall-clock deadlines."""
import math
import time


class ChessClock:
    def __init__(self, seconds=600, now=None):
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("Thời gian mỗi bên phải là số hữu hạn lớn hơn 0")
        self.initial_seconds = float(seconds)
        self.remaining = {True: float(seconds), False: float(seconds)}
        self.active = None
        self.flagged = None
        self._stamp = None
        self.now = now or time.monotonic

    def update(self, now=None):
        now = self.now() if now is None else now
        if self.active is not None and self._stamp is not None and self.flagged is None:
            elapsed = max(0.0, now - self._stamp)
            side = self.active
            self.remaining[side] = max(0.0, self.remaining[side] - elapsed)
            if self.remaining[side] <= 0:
                self.flagged = side
                self.active = None
        self._stamp = now if self.active is not None else None
        return self.flagged

    def run(self, side, now=None):
        now = self.now() if now is None else now
        self.update(now)
        if self.flagged is None:
            self.active = bool(side)
            self._stamp = now

    def pause(self, now=None):
        self.update(now)
        self.active = None
        self._stamp = None

    def to_dict(self):
        return {"initial_seconds": self.initial_seconds,
                "white_seconds": self.remaining[True], "black_seconds": self.remaining[False],
                "flagged": None if self.flagged is None else ("white" if self.flagged else "black")}

    @classmethod
    def from_dict(cls, data, now=None):
        if not isinstance(data, dict):
            raise ValueError("Dữ liệu đồng hồ không hợp lệ")
        clock = cls(data["initial_seconds"], now)
        for side, key in ((True, "white_seconds"), (False, "black_seconds")):
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= clock.initial_seconds:
                raise ValueError("Thời gian còn lại không hợp lệ")
            clock.remaining[side] = float(value)
        flag = data.get("flagged")
        if flag not in (None, "white", "black"):
            raise ValueError("Bên hết giờ không hợp lệ")
        clock.flagged = None if flag is None else flag == "white"
        if clock.flagged is None:
            if any(value == 0 for value in clock.remaining.values()):
                raise ValueError("Thiếu trạng thái hết giờ")
        elif clock.remaining[clock.flagged] != 0:
            raise ValueError("Bên hết giờ phải còn 0 giây")
        return clock  # Reopening a save is paused; time offline is never charged.


def clock_text(seconds):
    seconds = max(0, math.ceil(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"
