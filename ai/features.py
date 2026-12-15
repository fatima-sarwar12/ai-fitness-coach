"""Per-frame features for exercise recognition. Pure numpy, shared by training and the live app.

IMPORTANT: this exact file is used both to build the training data (Colab) and for live
prediction, so the two can never drift apart. Do not change it without retraining the model.

Per frame: 12 body landmarks (3D world coordinates, centred on the hips and divided by the
torso length, so body size and distance to the camera do not matter) = 36 numbers,
plus 6 joint angles (elbows, knees, hips) / 180  =>  42 features.
"""
from __future__ import annotations
import numpy as np

# BlazePose indices: shoulders, elbows, wrists, hips, knees, ankles (left, right)
KEY = (11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)
# positions inside KEY: 0 Lsh 1 Rsh 2 Lel 3 Rel 4 Lwr 5 Rwr 6 Lhip 7 Rhip 8 Lkn 9 Rkn 10 Lan 11 Ran
MIRROR_PERM = [1, 0, 3, 2, 5, 4, 7, 6, 9, 8, 11, 10]
ANGLE_TRIPLES = [(0, 2, 4), (1, 3, 5), (6, 8, 10), (7, 9, 11), (0, 6, 8), (1, 7, 9)]
ANGLE_MIRROR = [1, 0, 3, 2, 5, 4]
N_POINTS, N_ANGLES = len(KEY), len(ANGLE_TRIPLES)
N_FEATURES = N_POINTS * 3 + N_ANGLES  # 42
SEQ_FPS = 15      # features are resampled to this rate
SEQ_LEN = 30      # 30 steps at 15 fps = a 2 second window


def _angle3d(a, b, c) -> float:
    ba, bc = a - b, c - b
    d = np.linalg.norm(ba) * np.linalg.norm(bc)
    if d < 1e-9:
        return 0.0
    return float(np.degrees(np.arccos(np.clip(np.dot(ba, bc) / d, -1.0, 1.0))))


def frame_features(world) -> np.ndarray | None:
    """world: (33, >=3) BlazePose world landmarks (metres). Returns (42,) float32, or None."""
    w = np.asarray(world, dtype=float)[:, :3]
    pts = w[list(KEY)]
    hip_c, sh_c = pts[[6, 7]].mean(axis=0), pts[[0, 1]].mean(axis=0)
    torso = np.linalg.norm(sh_c - hip_c)
    if not np.isfinite(torso) or torso < 1e-3:
        return None
    rel = (pts - hip_c) / torso
    angs = [_angle3d(pts[i], pts[j], pts[k]) / 180.0 for i, j, k in ANGLE_TRIPLES]
    return np.concatenate([rel.ravel(), angs]).astype(np.float32)


def resample_uniform(times, feats, fps: float = SEQ_FPS):
    """times: seconds (ascending); feats: list of (42,) arrays or None for frames without a pose.
    Returns (M, 42) at `fps` (nearest frame, gaps filled from neighbours) or None if no pose at all."""
    times = np.asarray(times, dtype=float)
    ok = [i for i, f in enumerate(feats) if f is not None]
    if len(times) == 0 or not ok:
        return None
    grid = np.arange(times[0], times[-1] + 1e-9, 1.0 / fps)
    if len(grid) == 0:
        grid = times[:1]
    pos = np.clip(np.searchsorted(times, grid), 0, len(times) - 1)
    pos = np.where((pos > 0) & (np.abs(times[pos - 1] - grid) < np.abs(times[pos] - grid)), pos - 1, pos)
    ok_arr = np.array(ok)
    # for each grid point use the nearest frame that has a pose
    nearest_ok = ok_arr[np.abs(ok_arr[None, :] - pos[:, None]).argmin(axis=1)]
    return np.stack([feats[i] for i in nearest_ok]).astype(np.float32)


def fixed_windows(seq: np.ndarray, T: int = SEQ_LEN, stride: int = 5) -> np.ndarray:
    """Cut a (N, 42) sequence into (K, T, 42) windows. Short sequences are padded with the last frame."""
    n = len(seq)
    if n < T:
        seq = np.concatenate([seq, np.repeat(seq[-1:], T - n, axis=0)])
        n = T
    starts = range(0, n - T + 1, stride)
    return np.stack([seq[s:s + T] for s in starts])


def mirror_features(x: np.ndarray) -> np.ndarray:
    """Left/right mirror image of features (for augmentation)."""
    pts = x[..., :N_POINTS * 3].reshape(*x.shape[:-1], N_POINTS, 3)[..., MIRROR_PERM, :].copy()
    pts[..., 0] *= -1
    angs = x[..., N_POINTS * 3:][..., ANGLE_MIRROR]
    return np.concatenate([pts.reshape(*x.shape[:-1], -1), angs], axis=-1)


def rotate_y(x: np.ndarray, degrees: float) -> np.ndarray:
    """Turn the body about the vertical axis, as if the camera stood at another angle."""
    a = np.radians(degrees)
    pts = x[..., :N_POINTS * 3].reshape(*x.shape[:-1], N_POINTS, 3).copy()
    px, pz = pts[..., 0].copy(), pts[..., 2].copy()
    pts[..., 0] = px * np.cos(a) + pz * np.sin(a)
    pts[..., 2] = -px * np.sin(a) + pz * np.cos(a)
    return np.concatenate([pts.reshape(*x.shape[:-1], -1), x[..., N_POINTS * 3:]], axis=-1)
