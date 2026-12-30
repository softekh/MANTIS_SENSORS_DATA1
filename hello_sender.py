import cv2
import zmq
capture = cv2.VideoCapture("video.mp4")
ok, frame = capture.read()
capture.release()
if not ok:
    raise SystemExit("Could not read video.mp4. Run make_video.py first.")
ok, jpeg = cv2.imencode(".jpg", frame)
data = jpeg.tobytes()
print(f"raw frame: {frame.nbytes:,} bytes, as JPEG: {len(data):,} bytes")
with zmq.Context() as context, context.socket(zmq.PUSH) as socket:
    socket.bind("tcp://127.0.0.1:5555")
    print("Waiting for the receiver...")
    socket.send(data)