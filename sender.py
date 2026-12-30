"""Send video frames from a webcam or a file over a ZeroMQ PUB socket."""
import argparse
import json
import sys
import time
import cv2
import zmq
TOPIC = b"video"
DEFAULT_FPS = 30.0
def jpeg_quality(text):
    value = int(text)
    if not 1 <= value <= 100:
        raise argparse.ArgumentTypeError("must be between 1 and 100")
    return value
def non_negative_float(text):
    value = float(text)
    if not 0 <= value < float("inf"):
        raise argparse.ArgumentTypeError("must be 0 or more")
    return value
def parse_args():

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="0",
                        help="webcam number or path to a video file")
    parser.add_argument("--address", default="tcp://127.0.0.1:5555",
                        help="ZeroMQ address to bind")
    parser.add_argument("--encoding", choices=("jpeg", "raw"), default="jpeg",
                        help="how to encode each frame")
    parser.add_argument("--quality", type=jpeg_quality, default=80,
                        help="JPEG quality from 1 to 100; ignored for raw")
    parser.add_argument("--start-delay", type=non_negative_float, default=1.0,
                        help="seconds to wait for receivers before the first frame")
    return parser.parse_args()
def encode(frame, encoding, quality):
    if encoding == "raw":
        return memoryview(frame).cast("B")
    ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("OpenCV could not encode the frame as JPEG")
    return memoryview(jpeg).cast("B")
def make_header(frame_id, timestamp, shape, encoding):
    height, width, channels = shape
    return json.dumps({
        "frame_id": frame_id,
        "timestamp": timestamp,
        "width": width,
        "height": height,
        "channels": channels,
        "dtype": "uint8",
        "encoding": encoding,
    }).encode("utf-8")
def send_frames(socket, capture, args, is_file):
    """Send frames until the source ends or Ctrl+C. Return the number sent."""
    fps = capture.get(cv2.CAP_PROP_FPS)
    if not 0 < fps < 1000:  # some files report 0 or NaN
        fps = DEFAULT_FPS
    frame_id = 0
    try:
        time.sleep(args.start_delay)
        next_frame_at = time.perf_counter()
        while True:
            ok, frame = capture.read()
            if not ok:
                print("Source finished." if is_file else "Webcam stopped.")
                return frame_id

            timestamp = time.time()
            payload = encode(frame, args.encoding, args.quality)
            header = make_header(frame_id, timestamp, frame.shape, args.encoding)
            # Safe with copy=False because read() returns a new array every time.
            socket.send_multipart([TOPIC, header, payload], copy=False)
            frame_id += 1
            if is_file:
                # Aim at fixed points in time so small sleep errors do not add up.
                next_frame_at += 1 / fps
                delay = next_frame_at - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
                else:
                    next_frame_at = time.perf_counter()
    except KeyboardInterrupt:
        print("Stopped by user.")
        return frame_id
def send_end(socket, frame_count):
    header = make_header(frame_count, time.time(), (0, 0, 0), "end")
    # PUB drops messages when a queue is full, so send this one more than once.
    for _ in range(3):
        socket.send_multipart([TOPIC, header, b""])
        time.sleep(0.1)
def main():
    args = parse_args()
    is_file = not args.source.isdigit()
    capture = cv2.VideoCapture(args.source if is_file else int(args.source))
    context = zmq.Context()
    socket = context.socket(zmq.PUB)
    try:
        if not capture.isOpened():
            print(f"Cannot open source: {args.source}", file=sys.stderr)
            return 1
        socket.setsockopt(zmq.SNDHWM, 2)
        socket.setsockopt(zmq.LINGER, 1000)
        try:
            socket.bind(args.address)
        except zmq.ZMQError as error:
            print(f"Cannot bind {args.address}: {error}", file=sys.stderr)
            return 1
        print(f"Sending {args.source} on {args.address} as {args.encoding}. "
              "Press Ctrl+C to stop.")
        frame_count = send_frames(socket, capture, args, is_file)

        send_end(socket, frame_count)
        print(f"Sent {frame_count} frames.")
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        capture.release()
        socket.close()
        context.term()
if __name__ == "__main__":
    sys.exit(main())
