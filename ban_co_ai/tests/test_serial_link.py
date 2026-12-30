"""Tích hợp pyserial thật qua pseudo-terminal, có ACK/CRC và lỗi đường truyền."""
import os
import queue
import select
import threading
import time
import pytest
from protocol import LineBuffer, decode, encode
from serial_link import SerialLink

@pytest.mark.skipif(not hasattr(os,"openpty"), reason="Pseudo-terminal yêu cầu Linux/Unix")
def test_serial_bidirectional_crc_ack_and_frame_gap():
    master,slave=os.openpty()
    port=os.ttyname(slave)
    stop=threading.Event()
    received=[]
    missing=threading.Event()
    corrupt=threading.Event()
    def device():
        buffer=LineBuffer();sequence=0;last=0
        while not stop.is_set():
            if select.select([master],[],[],.01)[0]:
                for line in buffer.feed(os.read(master,1024)):
                    fields=decode(line)
                    if fields[0]=="L":
                        received.append(fields)
                        os.write(master,encode("A,"+fields[1]))
            now=time.monotonic()
            if now-last>.05:
                if missing.is_set(): sequence+=1;missing.clear()
                frame=encode(f"S,{sequence},0000000000000001,0000000000000000,0000000000000001")
                if corrupt.is_set(): frame=frame.replace(b"0000000000000001",b"0000000000000002",1);corrupt.clear()
                os.write(master,frame);sequence+=1;last=now
    thread=threading.Thread(target=device,daemon=True)
    thread.start()
    link=SerialLink(port,115200,list(range(64)),list(range(64)))
    link.set_leds(1<<9,1<<12)
    link.start()
    def wait_event(predicate,seconds=2):
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            try: event=link.events.get(timeout=.05)
            except queue.Empty: continue
            if predicate(event): return event
        raise AssertionError("Không nhận sự kiện UART mong đợi")
    try:
        event=wait_event(lambda e:e[0]=="report")
        assert event[1].occupied==1
        until=time.monotonic()+1
        while not received and time.monotonic()<until: time.sleep(.01)
        assert int(received[0][2],16)==1<<9
        assert int(received[0][3],16)==1<<12
        missing.set()
        wait_event(lambda e:e[0]=="down" and "Thiếu khung" in e[1])
        corrupt.set()
        wait_event(lambda e:e[0]=="down" and "hỏng" in e[1])
        assert link.crc_errors>=1
    finally:
        link.close();link.join(timeout=1)
        stop.set();thread.join(timeout=1)
        os.close(master);os.close(slave)

def test_queue_overflow_forces_resync():
    link=SerialLink("unused",115200,list(range(64)),list(range(64)))
    for i in range(257): link.publish(("report",i))
    kind,message=link.events.get_nowait()
    assert kind=="down" and "Tràn" in message
