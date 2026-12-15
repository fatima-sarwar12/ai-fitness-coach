"""MediaPipe BlazePose wrapper: frame in -> 33 landmarks in pixel coordinates out."""
from __future__ import annotations
import os
import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "pose_landmarker_lite.task")

# Body-only skeleton (indices of the 33 BlazePose landmarks)
CONNECTIONS = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24),
               (23, 25), (25, 27), (24, 26), (26, 28), (27, 29), (29, 31), (27, 31),
               (28, 30), (30, 32), (28, 32)]
BODY_POINTS = sorted({i for c in CONNECTIONS for i in c})


class PoseDetector:
    def __init__(self, model_path: str = DEFAULT_MODEL):
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Pose model not found: {model_path}\n"
                "Download pose_landmarker_lite.task (MediaPipe) into the 'models' folder.")
        opts = vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=model_path),
            running_mode=vision.RunningMode.VIDEO, num_poses=1,
            min_pose_detection_confidence=0.5, min_tracking_confidence=0.5)
        self._lm = vision.PoseLandmarker.create_from_options(opts)
        self._last_ts = -1
        self.last_world = None

    def detect(self, bgr: np.ndarray, ts_ms: int | None = None):
        """Returns array (33, 4): x, y in pixels, z (relative), visibility. None if no person."""
        h, w = bgr.shape[:2]
        ts = int(ts_ms if ts_ms is not None else self._last_ts + 33)
        ts = max(ts, self._last_ts + 1)  # MediaPipe needs strictly increasing timestamps
        self._last_ts = ts
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        res = self._lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
        if not res.pose_landmarks:
            self.last_world = None
            return None
        # 3D landmarks in metres (hip-centred): angles from these depend much less on camera angle
        wl = res.pose_world_landmarks[0] if res.pose_world_landmarks else None
        self.last_world = (np.array([[p.x, p.y, p.z, p.visibility] for p in wl], dtype=float)
                           if wl else None)
        pts = res.pose_landmarks[0]
        # pixel coordinates, so joint angles are not distorted by the frame's aspect ratio
        return np.array([[p.x * w, p.y * h, p.z, p.visibility] for p in pts], dtype=float)

    def close(self):
        self._lm.close()


def draw_skeleton(img: np.ndarray, lm: np.ndarray, min_vis: float = 0.5) -> None:
    for a, b in CONNECTIONS:
        if lm[a][3] >= min_vis and lm[b][3] >= min_vis:
            cv2.line(img, (int(lm[a][0]), int(lm[a][1])), (int(lm[b][0]), int(lm[b][1])), (80, 220, 100), 3)
    for i in BODY_POINTS:
        if lm[i][3] >= min_vis:
            cv2.circle(img, (int(lm[i][0]), int(lm[i][1])), 5, (0, 120, 255), -1)
