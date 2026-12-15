"""Movements that only look like a rep must not be counted. Run: python tests/test_posture.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np

from ai.geometry import posture
from ai.rep_counter import RepCounter, wrong_posture


def body(shoulder, elbow, wrist, hip):
    lm = np.zeros((33, 4))
    for idx, p in (((11, 12), shoulder), ((13, 14), elbow), ((15, 16), wrist), ((23, 24), hip)):
        for i in idx:
            lm[i] = (p[0], p[1], 0, 1.0)
    return lm


standing_arms_up = body((300, 200), (340, 180), (330, 120), (300, 380))
standing_arms_down = body((300, 200), (305, 290), (310, 370), (300, 380))
pushup_position = body((200, 300), (210, 350), (205, 400), (380, 310))

assert wrong_posture("push_up", posture(standing_arms_up)), "standing with arms up must not be a push-up"
assert wrong_posture("push_up", posture(standing_arms_down)), "standing must not be a push-up"
assert wrong_posture("push_up", posture(pushup_position)) is None
assert wrong_posture("biceps_curl", posture(standing_arms_up)), "overhead arms must not be a curl"
assert wrong_posture("biceps_curl", posture(standing_arms_down)) is None
assert wrong_posture("squat", posture(pushup_position)), "lying down must not be a squat"
assert wrong_posture("squat", posture(standing_arms_down)) is None

# a half-done rep is forgotten when the body leaves the position
c = RepCounter("push_up", smooth=1)
c.update({"elbow": 90})
c.abort()
c.update({"elbow": 170})
assert c.reps == 0
print("posture tests passed")
