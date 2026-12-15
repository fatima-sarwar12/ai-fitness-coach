import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from ai.features import (frame_features, resample_uniform, fixed_windows, mirror_features, rotate_y,
                           N_FEATURES, SEQ_LEN, KEY)


def fake_world(seed=0):
    rng = np.random.default_rng(seed)
    w = rng.normal(0, 0.3, (33, 3))
    w[[23, 24]] = [[-0.1, 0, 0], [0.1, 0, 0]]       # hips
    w[[11, 12]] = [[-0.15, -0.5, 0], [0.15, -0.5, 0]]  # shoulders 0.5 m above
    return w


def test_feature_shape_and_scale_invariance():
    w = fake_world()
    f = frame_features(w)
    assert f.shape == (N_FEATURES,) and np.isfinite(f).all()
    # same pose twice as big, shifted: features must not change
    f2 = frame_features(w * 2.0 + 5.0)
    assert np.allclose(f, f2, atol=1e-4)


def test_degenerate_pose_returns_none():
    assert frame_features(np.zeros((33, 3))) is None


def test_mirror_twice_is_identity_and_swaps_sides():
    x = np.stack([frame_features(fake_world(s)) for s in range(5)])
    assert np.allclose(mirror_features(mirror_features(x)), x, atol=1e-6)
    f = frame_features(fake_world())
    m = mirror_features(f)
    assert np.isclose(m[36], f[37])  # left elbow angle <-> right elbow angle


def test_rotation_keeps_angles_and_is_reversible():
    x = frame_features(fake_world())
    r = rotate_y(x, 30)
    assert np.allclose(r[36:], x[36:]) and not np.allclose(r[:36], x[:36])
    assert np.allclose(rotate_y(r, -30), x, atol=1e-5)


def test_resample_fills_gaps_and_rate():
    f = frame_features(fake_world())
    times = np.arange(0, 3, 1 / 30)                   # 30 fps source, 3 s
    feats = [f if i % 7 else None for i in range(len(times))]   # some frames missing
    out = resample_uniform(times, feats, 15)
    assert out is not None and abs(len(out) - 45) <= 1 and np.isfinite(out).all()
    assert resample_uniform(times, [None] * len(times)) is None


def test_windows():
    seq = np.random.rand(100, N_FEATURES).astype(np.float32)
    w = fixed_windows(seq, SEQ_LEN, 5)
    assert w.shape == (15, SEQ_LEN, N_FEATURES)
    short = fixed_windows(seq[:10], SEQ_LEN, 5)       # shorter than a window: padded, one window
    assert short.shape == (1, SEQ_LEN, N_FEATURES)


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
