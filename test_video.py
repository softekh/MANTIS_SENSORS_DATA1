import cv2
import numpy as np
WIDTH, HEIGHT, FPS, FRAMES = 640, 480, 30, 300
writer = cv2.VideoWriter(
    "video.mp4", cv2.VideoWriter_fourcc(*"mp4v"), FPS, (WIDTH, HEIGHT)
)
if not writer.isOpened():
    raise SystemExit("OpenCV could not create video.mp4")
for number in range(FRAMES):
    frame = np.full((HEIGHT, WIDTH, 3), (60, 40, 30), dtype=np.uint8)
    x = number * 2 % (WIDTH - 80)
    cv2.rectangle(frame, (x, 350), (x + 80, 430), (0, 200, 255), -1)
    cv2.putText(frame, str(number), (200, 250),
                cv2.FONT_HERSHEY_SIMPLEX, 4, (255, 255, 255), 6)
    writer.write(frame)
writer.release()
print(f"Created video.mp4 with {FRAMES} frames")