import cv2
import numpy as np
import zmq
first = None
with zmq.Context() as context, context.socket(zmq.SUB) as socket:
    socket.linger = 0
    socket.subscribe(b"video")
    socket.connect("tcp://127.0.0.1:5555")
    print("Waiting for video. Click the window and press q to stop.")
    while True:
        if socket.poll(50):
            topic, number, data = socket.recv_multipart()
            if first is None:
                first = int(number)
                print("First frame received:", first)
            frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
            cv2.imshow("Stream", frame)
        if cv2.waitKey(1) == ord("q"):
            break
cv2.destroyAllWindows()