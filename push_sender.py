# file: push_sender.py
import time
import cv2
import zmq
capture = cv2.VideoCapture("video.mp4")
if not capture.isOpened():
    raise SystemExit("Could not open the video")
with zmq.Context() as context, context.socket(zmq.PUSH) as socket:
    socket.sndhwm = 10
    socket.bind("tcp://127.0.0.1:5555")
    time.sleep(1)  # let all the workers connect, so the frames are shared
    number = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        ok, jpeg = cv2.imencode(".jpg", frame)
        socket.send_multipart([str(number).encode(), jpeg.tobytes()])
        number += 1
capture.release()
print(f"Sent {number} frames")
