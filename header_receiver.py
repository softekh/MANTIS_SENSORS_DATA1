# file: drain_receiver.py
import json
import time
import cv2
import numpy as np
import zmq
WORK_SECONDS = 0.1
TIMEOUT_SECONDS = 15
def read_newest(socket):
    """Read all waiting messages. Return (newest frame, skipped, ended)."""
    newest = None
    skipped = 0
    while True:
        try:
            topic, header, data = socket.recv_multipart(zmq.NOBLOCK)
        except zmq.Again:  # nothing is waiting any more
            return newest, skipped, False
        info = json.loads(header)
        if info["encoding"] == "end":
            return newest, skipped, True
        if newest is not None:
            skipped += 1
        newest = (info, data)
shown = 0
total_skipped = 0
with zmq.Context() as context, context.socket(zmq.SUB) as socket:
    socket.linger = 0
    socket.rcvhwm = 2  # must be set before connect
    socket.subscribe(b"video")
    socket.connect("tcp://127.0.0.1:5555")
    print("Waiting for video. Press q in the window to stop.")
    last_message = time.monotonic()
    while True:
        if socket.poll(50):
            last_message = time.monotonic()
            newest, skipped, ended = read_newest(socket)
            total_skipped += skipped
            if newest is not None:
                info, data = newest
                frame = cv2.imdecode(
                    np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR
                )
                cv2.imshow("Drain", frame)
                time.sleep(WORK_SECONDS)
                shown += 1
                delay = time.time() - info["timestamp"]
                if shown % 10 == 0:
                    print(f"frame {info['frame_id']}: delay {delay:.3f} s")
            if ended:
                print("The video ended")
                break
        if time.monotonic() - last_message > TIMEOUT_SECONDS:
            print("No frames arrived. Is the sender running?")
            break
        if cv2.waitKey(1) == ord("q"):
            break
cv2.destroyAllWindows()
print(f"Shown {shown}, skipped {total_skipped}")
