"""Receive video frames from a ZeroMQ SUB socket and display them."""
import argparse
from html import parser
import json
import sys
import time
import cv2
import numpy as np
import zmq
TOPIC = b"video"
WINDOW = "ZeroMQ video"
MAX_SIDE = 8192
MAX_HEADER_BYTES = 4096
MAX_DRAIN = 100
POLL_MS = 50
REPORT_SECONDS = 2.0
def positive_float(text):
    value = float(text)
    if not 0 < value < float("inf"):
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value
def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", default="tcp://127.0.0.1:5555",
                        help="ZeroMQ address to connect to")
    parser.add_argument("--timeout", type=positive_float, default=10.0,
                        help="exit after this many seconds without a valid message")
    parser.add_argument("--no-display", action="store_true",
                        help="receive and measure without opening a window")

    return parser.parse_args()
def parse_message(parts):
    """Check a message and return (header, payload). Raise ValueError if bad."""
    if len(parts) != 3:
        raise ValueError(f"expected 3 parts, got {len(parts)}")
    if len(parts[1]) > MAX_HEADER_BYTES:
        raise ValueError("header is too large")
    header = json.loads(parts[1].bytes.decode("utf-8"))
    payload = parts[2].buffer
    if not isinstance(header, dict):
        raise ValueError("header is not a JSON object")
    for name in ("frame_id", "width", "height", "channels"):
        # type() instead of isinstance() because True is also an int in Python.
        if type(header.get(name)) is not int or header[name] < 0:
            raise ValueError(f"bad {name}")
    if type(header.get("timestamp")) not in (int, float):
        raise ValueError("bad timestamp")
    if not 0 < header["timestamp"] < 1e11:
        raise ValueError("timestamp out of range")
    if header.get("dtype") != "uint8":
        raise ValueError("unsupported dtype")
    encoding = header.get("encoding")
    if encoding == "end":
        return header, payload
    if encoding not in ("jpeg", "raw"):
        raise ValueError("unsupported encoding")
    width, height, channels = header["width"], header["height"], header["channels"]
    if not (1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE):
        raise ValueError("frame size out of range")
    if channels != 3:
        raise ValueError("unsupported number of channels")
    if encoding == "raw" and payload.nbytes != width * height * channels:
        raise ValueError("payload size does not match the header")
    if encoding == "jpeg" and payload.nbytes == 0:
        raise ValueError("empty JPEG payload")
    return header, payload
def decode(header, payload):
    """Rebuild the image. Raise ValueError if the data is bad."""
    shape = (header["height"], header["width"], header["channels"])
    data = np.frombuffer(payload, dtype=np.uint8)
    if header["encoding"] == "raw":
        return data.reshape(shape)
    try:
        frame = cv2.imdecode(data, cv2.IMREAD_COLOR)

    except cv2.error as error:
        raise ValueError("JPEG decoding failed") from error
    if frame is None or frame.shape != shape:
        raise ValueError("JPEG data does not match the header")
    return frame
class Stats:
    def __init__(self):
        self.shown = 0    # decoded and handed to the display
        self.skipped = 0  # received, but replaced by a newer frame
        self.lost = 0     # never received
        self.last_id = None
        self.start_window()
    def start_window(self):
        self.window_start = time.perf_counter()
        self.window_frames = 0
        self.window_latency = 0.0
    def saw_id(self, frame_id):
        # A smaller id means the sender restarted, so there is no gap to count.
        if self.last_id is not None and frame_id > self.last_id:
            self.lost += frame_id - self.last_id - 1
        self.last_id = frame_id
    def saw_end(self, frame_count):
        if self.last_id is not None:
            self.lost += max(0, frame_count - self.last_id - 1)
    def add_shown(self, latency):
        self.shown += 1
        self.window_frames += 1
        self.window_latency += latency
    def report_if_due(self):
        elapsed = time.perf_counter() - self.window_start
        if elapsed < REPORT_SECONDS:
            return
        if self.window_frames:
            fps = self.window_frames / elapsed
            latency_ms = 1000 * self.window_latency / self.window_frames
            print(f"{fps:.1f} FPS | latency {latency_ms:.1f} ms | "
                  f"skipped {self.skipped} | lost {self.lost}")
        self.start_window()
def receive_newest(socket, stats):
    """Empty the queue. Return (newest message or None, end seen, any valid)."""
    newest = None
    ended = False

    valid = False
    for _ in range(MAX_DRAIN):
        try:
            parts = socket.recv_multipart(zmq.NOBLOCK, copy=False)
        except zmq.Again:
            break
        try:
            header, payload = parse_message(parts)
        except ValueError as error:
            print(f"Ignored a bad message: {error}", file=sys.stderr)
            continue
        valid = True
        if header["encoding"] == "end":
            stats.saw_end(header["frame_id"])
            ended = True
            break
        stats.saw_id(header["frame_id"])
        if newest is not None:
            stats.skipped += 1
        newest = (header, payload)
    return newest, ended, valid
def user_quit():
    if cv2.waitKey(1) & 0xFF == ord("q"):
        return True
    return cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1
def receive_frames(socket, args, stats):
    """Run until the stream ends, times out, or the user quits."""
    poller = zmq.Poller()
    poller.register(socket, zmq.POLLIN)
    last_message_at = time.perf_counter()
    while True:
        # A short poll keeps the window and Ctrl+C responsive between frames.
        if poller.poll(POLL_MS):
            newest, ended, valid = receive_newest(socket, stats)
            if valid:
                last_message_at = time.perf_counter()
            if newest is not None:
                header, payload = newest
                try:
                    frame = decode(header, payload)
                except ValueError as error:
                    print(f"Ignored a bad frame: {error}", file=sys.stderr)
                else:
                    stats.add_shown(time.time() - header["timestamp"])
                    if not args.no_display:
                        cv2.imshow(WINDOW, frame)

            if ended:
                return "End of stream."
        stats.report_if_due()
        if not args.no_display and user_quit():
            return "Stopped by user."
        if time.perf_counter() - last_message_at > args.timeout:
            return f"No valid message for {args.timeout:g} seconds."
def main():
    args = parse_args()
    stats = Stats()
    context = zmq.Context()
    socket = context.socket(zmq.SUB)
    try:
        socket.setsockopt(zmq.RCVHWM, 2)
        socket.setsockopt(zmq.LINGER, 0)
        socket.setsockopt(zmq.SUBSCRIBE, TOPIC)
        try:
            socket.connect(args.address)
        except zmq.ZMQError as error:
            print(f"Cannot connect to {args.address}: {error}", file=sys.stderr)
            return 1
        if not args.no_display:
            cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
        keys = "Ctrl+C" if args.no_display else "q or Ctrl+C"
        print(f"Waiting for video on {args.address}. Press {keys} to stop.")
        print(receive_frames(socket, args, stats))
    except KeyboardInterrupt:
        print("Stopped by user.")
    finally:
        if not args.no_display:
            cv2.destroyAllWindows()
        socket.close()
        context.term()
    print(f"Shown {stats.shown} | skipped {stats.skipped} | lost {stats.lost}")
    return 0
if __name__ == "__main__":
    sys.exit(main())
