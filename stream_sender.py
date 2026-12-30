# file: stream_sender.py
import time
import cv2
import zmq
START_DELAY = 1  # seconds; lesson 5 changes this
TOPIC = b"video"
capture = cv2.VideoCapture("video.mp4")  # use 0 instead of the name for a webcam
if not capture.isOpened():
    raise SystemExit("Could not open the video")
with zmq.Context() as context, context.socket(zmq.PUB) as socket:
    socket.linger = 1000
    socket.bind("tcp://127.0.0.1:5555")
    time.sleep(START_DELAY)
    number = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        ok, jpeg = cv2.imencode(".jpg", frame)
        socket.send_multipart([TOPIC, str(number).encode(), jpeg.tobytes()])
        number += 1
        time.sleep(1 / 30)  # remove this line for a webcam
capture.release()
print(f"Sent {number} frames")