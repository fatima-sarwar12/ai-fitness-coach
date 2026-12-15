import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("LLM_API_KEY", None)

from ai.geometry import angle
from ai.rep_counter import RepCounter
from backend.coach import get_feedback, rule_based_feedback


def wave(top, bottom, reps, frames=30):
    """Smooth up->down->up movement: angle goes top -> bottom -> top, `reps` times."""
    out = []
    for _ in range(reps):
        for f in range(frames):
            t = f / frames
            out.append(bottom + (top - bottom) * (0.5 + 0.5 * math.cos(2 * math.pi * t)))
    out.append(top)
    return out


def run(ex, seq, body=175):
    c = RepCounter(ex)
    for a in seq:
        key = "knee" if ex == "squat" else "elbow"
        c.update({key: a, "body_line": body})
    return c


def test_angle_basic():
    assert abs(angle((0, 1), (0, 0), (1, 0)) - 90) < 1e-6
    assert abs(angle((1, 0), (0, 0), (-1, 0)) - 180) < 1e-6


def test_angle_3d_sees_depth_that_2d_misses():
    # camera looks along z: hip, knee, ankle almost overlap in x,y but are bent in z
    hip, knee, ankle = (0, 0, 0.0), (0, -1, 0.9), (0, -2, 0.0)
    assert angle(hip, knee, ankle, dims=2) > 175       # looks straight in 2D
    assert 80 < angle(hip, knee, ankle, dims=3) < 120  # clearly bent in 3D


def test_squat_counts_and_good_form():
    c = run("squat", wave(175, 85, 8))
    assert c.reps == 8 and c.summary()["form"] == "Good"


def test_squat_shallow_detected():
    c = run("squat", wave(175, 112, 5))  # counts (<120) but not deep enough (>100)
    s = c.summary()
    assert c.reps == 5 and s["form"] == "Needs Improvement" and s["issues"]["shallow_squat"] == 5


def test_pushup_hips_sag():
    c = run("push_up", wave(170, 85, 4), body=135)
    assert c.reps == 4 and c.summary()["issues"].get("hips_not_aligned") == 4


def test_curl_partial_range_not_counted():
    c = run("biceps_curl", wave(165, 110, 5))  # never reaches <80, so no reps
    assert c.reps == 0


def test_curl_full():
    c = run("biceps_curl", wave(165, 45, 6))
    assert c.reps == 6 and c.summary()["form"] == "Good"


def test_jitter_does_not_double_count():
    seq = [a + (3 if i % 2 else -3) for i, a in enumerate(wave(175, 85, 5))]
    assert run("squat", seq).reps == 5


def test_feedback_falls_back_without_key():
    import os
    saved, os.environ["LLM_API_KEY"] = os.environ.get("LLM_API_KEY"), ""   # a key in .env must not change this test
    try:
        text, src = get_feedback({"exercise": "squat", "reps": 8, "form": "Needs Improvement",
                                  "issues": {"shallow_squat": 6}})
    finally:
        if saved is None:
            del os.environ["LLM_API_KEY"]
        else:
            os.environ["LLM_API_KEY"] = saved
    assert src == "rules" and "deeper" in text


def test_feedback_zero_reps():
    assert "haven't counted" in rule_based_feedback({"exercise": "squat", "reps": 0, "issues": {}})


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("PASS", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    print("\nall passed" if not fails else f"\n{fails} failed")
    sys.exit(1 if fails else 0)
