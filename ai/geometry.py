"""Joint-angle maths. Works on MediaPipe BlazePose landmarks (33 points)."""
from __future__ import annotations
import numpy as np

# MediaPipe BlazePose landmark indices
L_SHOULDER, R_SHOULDER = 11, 12
L_ELBOW, R_ELBOW = 13, 14
L_WRIST, R_WRIST = 15, 16
L_HIP, R_HIP = 23, 24
L_KNEE, R_KNEE = 25, 26
L_ANKLE, R_ANKLE = 27, 28


def angle(a, b, c, dims: int = 2) -> float:
    """Angle in degrees at point b, formed by a-b-c (uses x,y; with dims=3 also z)."""
    a, b, c = (np.asarray(p[:dims], dtype=float) for p in (a, b, c))
    ba, bc = a - b, c - b
    denom = np.linalg.norm(ba) * np.linalg.norm(bc)
    if denom < 1e-9:
        return float("nan")
    cos = np.clip(np.dot(ba, bc) / denom, -1.0, 1.0)
    return float(np.degrees(np.arccos(cos)))


def _side_angle(lm, left_idx, right_idx):
    """Compute the angle on the side whose joints are more visible, if visibility is given."""
    def vis(i):
        return lm[i][3] if len(lm[i]) > 3 else 1.0
    l_vis = min(vis(i) for i in left_idx)
    r_vis = min(vis(i) for i in right_idx)
    idx = left_idx if l_vis >= r_vis else right_idx
    return angle(lm[idx[0]], lm[idx[1]], lm[idx[2]]), max(l_vis, r_vis)


def posture(lm, world=None) -> dict:
    """How the body is placed, used to reject movements that only look like a rep.

    torso_tilt: 0 = upright, 90 = lying flat (None if hips are not visible).
    wrists_low / elbows_low: the hand / elbow is below the shoulder (image y grows downwards).
    """
    def vis(i):
        return lm[i][3] if len(lm[i]) > 3 else 1.0
    side = 0 if min(vis(L_SHOULDER), vis(L_HIP)) >= min(vis(R_SHOULDER), vis(R_HIP)) else 1
    shoulder, hip = (L_SHOULDER, R_SHOULDER)[side], (L_HIP, R_HIP)[side]
    tilt = None
    if min(vis(shoulder), vis(hip)) >= 0.5:
        pts = world if world is not None else lm
        v = np.asarray(pts[shoulder][:3], dtype=float) - np.asarray(pts[hip][:3], dtype=float)
        if world is None:
            v[2] = 0.0          # pixel depth is too rough to use
        n = np.linalg.norm(v)
        if n > 1e-9:
            tilt = float(np.degrees(np.arccos(np.clip(abs(v[1]) / n, 0.0, 1.0))))
    arm = 0 if vis(L_ELBOW) >= vis(R_ELBOW) else 1
    sh_y = lm[(L_SHOULDER, R_SHOULDER)[arm]][1]
    return {
        "torso_tilt": tilt,
        "wrists_low": bool(lm[(L_WRIST, R_WRIST)[arm]][1] > sh_y),
        "elbows_low": bool(lm[(L_ELBOW, R_ELBOW)[arm]][1] > sh_y),
    }


def body_angles(lm, world=None) -> dict:
    """lm: 33 landmarks (x, y in pixels, z, visibility). world: optional 33 world landmarks (metres).

    Returns knee, elbow and body-line (shoulder-hip-ankle) angles plus the visibility of the
    joints each one needs, so an exercise only depends on its own joints.

    The knee angle uses the 3D world landmarks when given: a squat filmed from the front looks
    almost straight in 2D (min ~138 deg) but reaches ~90 deg in 3D. Elbow and body line stay 2D,
    which measured better for side-view curls and push-ups.
    """
    knee, v_knee = _side_angle(lm, (L_HIP, L_KNEE, L_ANKLE), (R_HIP, R_KNEE, R_ANKLE))
    if world is not None:
        l_vis = min(lm[i][3] for i in (L_HIP, L_KNEE, L_ANKLE))
        r_vis = min(lm[i][3] for i in (R_HIP, R_KNEE, R_ANKLE))
        side = (L_HIP, L_KNEE, L_ANKLE) if l_vis >= r_vis else (R_HIP, R_KNEE, R_ANKLE)
        knee = angle(world[side[0]], world[side[1]], world[side[2]], dims=3)
    elbow, v_elbow = _side_angle(lm, (L_SHOULDER, L_ELBOW, L_WRIST), (R_SHOULDER, R_ELBOW, R_WRIST))
    body, v_body = _side_angle(lm, (L_SHOULDER, L_HIP, L_ANKLE), (R_SHOULDER, R_HIP, R_ANKLE))
    return {
        "knee": knee, "elbow": elbow, "body_line": body,
        # visibility of the joints each angle needs, so an exercise only depends on its own joints
        "vis_knee": v_knee, "vis_elbow": v_elbow, "vis_body": v_body,
        **posture(lm, world),
    }
