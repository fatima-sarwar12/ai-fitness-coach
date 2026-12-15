"""Turn a video file into a (M, 42) feature sequence at 15 fps. Used to build the training data.

Self-contained apart from ai.features (in Colab both files are pasted into the notebook).
"""
from __future__ import annotations
import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

try:                                    # local project
    from ai.features import frame_features, resample_uniform, SEQ_FPS
except ImportError:                     # Colab: features code is defined in an earlier cell
    pass


def make_landmarker(model_path: str):
    opts = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=model_path),
        running_mode=vision.RunningMode.VIDEO, num_poses=1)
    return vision.PoseLandmarker.create_from_options(opts)


def extract_video(path: str, model_path: str, fps: float = SEQ_FPS, max_width: int = 480, max_seconds: float = 40):
    """Returns (M, 42) float32 or None when the video cannot be read or has no usable pose.
    Only frames close to the target `fps` are processed (the rest are skipped), which keeps this fast.
    A fresh landmarker is created per video because MediaPipe needs timestamps to start at 0."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return None
    landmarker = make_landmarker(model_path)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    times, feats, i, next_t, last_ts = [], [], 0, 0.0, -1
    while True:
        t = i / src_fps
        if t > max_seconds or not cap.grab():
            break
        if t + 1e-9 >= next_t:
            ok, frame = cap.retrieve()
            if not ok:
                break
            h, w = frame.shape[:2]
            if w > max_width:
                frame = cv2.resize(frame, (max_width, int(h * max_width / w)))
            ts = max(int(t * 1000), last_ts + 1)
            last_ts = ts
            res = landmarker.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), ts)
            f = None
            if res.pose_world_landmarks:
                wl = res.pose_world_landmarks[0]
                f = frame_features(np.array([[p.x, p.y, p.z] for p in wl]))
            times.append(t); feats.append(f)
            next_t += 1.0 / fps
        i += 1
    cap.release()
    landmarker.close()
    if len(times) < 3 or sum(f is not None for f in feats) < 0.5 * len(feats):
        return None
    return resample_uniform(times, feats, fps)
