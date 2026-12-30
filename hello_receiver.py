
import cv2
import numpy as np
import zmq
with zmq.Context() as context, context.socket(zmq.PULL) as socket:
    socket.connect("tcp://127.0.0.1:5555")
    data = socket.recv()
frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
print(f"received {len(data):,} bytes, picture shape {frame.shape}")
cv2.imwrite("received.png", frame)
print("saved received.png")