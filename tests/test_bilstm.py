"""Needs PyTorch (training only). Skipped automatically if torch is not installed."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np

try:
    import torch
except ImportError:
    print("SKIP: PyTorch not installed (only needed for training/tests of the BiLSTM)")
    sys.exit(0)

from ai.features import N_FEATURES, SEQ_LEN
from ai.classifier import BiLSTMModel, ExerciseDetector
from ai.training.bilstm import ExerciseBiLSTM, export_npz, train_bilstm, eval_windows, predict_probs, video_level

CLASSES = ["squat", "push_up", "biceps_curl", "other"]


def tmp_npz():
    return os.path.join(tempfile.mkdtemp(), "m.npz")


def test_numpy_inference_matches_torch():
    torch.manual_seed(0)
    m = ExerciseBiLSTM(N_FEATURES, 64, 4).eval()
    mean = np.random.rand(N_FEATURES).astype(np.float32); std = (np.random.rand(N_FEATURES) + 0.5).astype(np.float32)
    p = tmp_npz(); export_npz(m, mean, std, CLASSES, p)
    nm = BiLSTMModel(p)
    assert nm.classes == CLASSES and nm.seq_len == SEQ_LEN
    X = np.random.randn(6, SEQ_LEN, N_FEATURES).astype(np.float32)
    ref = predict_probs(m, X, mean, std)
    got = np.stack([nm.predict_proba(x) for x in X])
    assert np.abs(ref - got).max() < 1e-4, np.abs(ref - got).max()


def synthetic(n_per_class, rng):
    """4 classes that differ by movement frequency/phase, enough to check that learning works."""
    seqs, ys = [], []
    for c in range(4):
        for _ in range(n_per_class):
            L = int(rng.integers(120, 220)); t = np.arange(L) / 15.0
            x = rng.normal(0, 0.05, (L, N_FEATURES)).astype(np.float32)
            x[:, 36 + c] += np.sin(2 * np.pi * (0.4 + 0.3 * c) * t + rng.uniform(0, 6)) * 0.4
            x[:, 3 * c:3 * c + 3] += np.sin(2 * np.pi * (0.3 + 0.2 * c) * t)[:, None] * 0.5
            seqs.append(x); ys.append(c)
    return seqs, ys


def test_training_learns_and_exported_model_agrees():
    rng = np.random.default_rng(1)
    trX, trY = synthetic(10, rng); vaX, vaY = synthetic(4, rng)
    model, mean, std, hist = train_bilstm(trX, trY, vaX, vaY, 4, epochs=12, patience=12,
                                          windows_per_epoch=600, log=lambda *_: None)
    assert max(hist["val_vid_acc"]) >= 0.9, hist["val_vid_acc"]
    p = tmp_npz(); export_npz(model, mean, std, CLASSES, p)
    X, y, vid = eval_windows(vaX, vaY)
    ref = predict_probs(model, X, mean, std)
    nm = BiLSTMModel(p)
    got = np.stack([nm.predict_proba(x) for x in X[:20]])
    assert np.abs(ref[:20] - got).max() < 1e-4
    assert (video_level(ref, vid, len(vaX)).argmax(1) == np.asarray(vaY)).mean() >= 0.9


def _world():
    from tests.test_features import fake_world
    return fake_world()


def _detector(probs):
    m = ExerciseBiLSTM(N_FEATURES, 64, 4).eval()
    p = tmp_npz(); export_npz(m, np.zeros(N_FEATURES, np.float32), np.ones(N_FEATURES, np.float32), CLASSES, p)
    d = ExerciseDetector(p, min_conf=0.7, agree=3, every_s=0.5)
    d.model.predict_proba = lambda w: np.array(probs)   # fixed answer, to test only the decision logic
    return d


def _feed(d, seconds=6, fps=30):
    out = None
    for i in range(int(seconds * fps)):
        out = d.push(i / fps, _world())
    return out


def test_detector_decides_only_when_confident_and_consistent():
    assert _feed(_detector([0.9, 0.05, 0.03, 0.02])) == "squat"
    assert _feed(_detector([0.4, 0.3, 0.2, 0.1])) is None          # low confidence
    assert _feed(_detector([0.02, 0.03, 0.05, 0.9])) is None       # confident 'other'


def test_detector_waits_for_a_full_window():
    d = _detector([0.9, 0.05, 0.03, 0.02])
    assert all(d.push(i / 30, _world()) is None for i in range(30))   # only 1 s of video so far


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
