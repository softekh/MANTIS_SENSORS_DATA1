import cv2
import numpy as np
import zmq
count = 0
with zmq.Context() as context, context.socket(zmq.PULL) as socket:
    socket.rcvhwm = 10
    socket.connect("tcp://127.0.0.1:5555")
    print("Waiting up to 30 seconds for frames...")
    # Wait longer for the first frame than for the following ones.
    while socket.poll(30000 if count == 0 else 3000):
        number, data = socket.recv_multipart()
        frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        brightness = frame.mean()
        count += 1
        if count % 50 == 0:
            print(f"frame {int(number)}: brightness {brightness:.1f}")
print(f"This worker processed {count} frames")