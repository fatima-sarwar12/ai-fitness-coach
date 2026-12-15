"""Exercise recognition from a 2-second window of pose features, using our trained BiLSTM.

Inference is plain numpy (no PyTorch needed in the app). The weights come from
training/bilstm.py::export_npz, trained in Colab on landmark sequences.
"""
from __future__ import annotations
import os
from collections import deque
import numpy as np
from .features import frame_features, resample_uniform, SEQ_LEN, SEQ_FPS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_WEIGHTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "exercise_bilstm.npz")


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def _lstm_direction(x, w_ih, w_hh, b, reverse):
    """One LSTM direction; PyTorch gate order is input, forget, cell, output."""
    T, H = x.shape[0], w_hh.shape[1]
    h, c = np.zeros(H), np.zeros(H)
    out = np.zeros((T, H))
    for t in (range(T - 1, -1, -1) if reverse else range(T)):
        z = w_ih @ x[t] + w_hh @ h + b
        i, f, g, o = z[:H], z[H:2 * H], z[2 * H:3 * H], z[3 * H:]
        c = _sigmoid(f) * c + _sigmoid(i) * np.tanh(g)
        h = _sigmoid(o) * np.tanh(c)
        out[t] = h
    return out


class BiLSTMModel:
    def __init__(self, path: str = DEFAULT_WEIGHTS):
        d = np.load(path, allow_pickle=False)
        self.p = {k: d[k].astype(np.float64) for k in
                  ("w_ih_f", "w_hh_f", "b_f", "w_ih_r", "w_hh_r", "b_r", "fc1_w", "fc1_b", "fc2_w", "fc2_b",
                   "mean", "std")}
        self.classes = [str(c) for c in d["classes"]]
        self.seq_len, self.fps = int(d["seq_len"]), float(d["seq_fps"])

    def predict_proba(self, window: np.ndarray) -> np.ndarray:
        """window: (T, 42) raw features -> class probabilities."""
        p = self.p
        x = (np.asarray(window, dtype=np.float64) - p["mean"]) / p["std"]
        out = np.concatenate([_lstm_direction(x, p["w_ih_f"], p["w_hh_f"], p["b_f"], False),
                              _lstm_direction(x, p["w_ih_r"], p["w_hh_r"], p["b_r"], True)], axis=1)
        h = np.maximum(out.mean(axis=0) @ p["fc1_w"].T + p["fc1_b"], 0.0)
        z = h @ p["fc2_w"].T + p["fc2_b"]
        e = np.exp(z - z.max())
        return e / e.sum()


def weights_available(path: str = DEFAULT_WEIGHTS) -> bool:
    return os.path.exists(path)


class ExerciseDetector:
    """Live helper: push (time, world landmarks) per frame, ask which exercise is being done.

    A decision needs the SAME confident answer several times in a row, and 'other' or a low
    confidence means 'not sure', so the app never forces a wrong exercise on the user.
    """

    def __init__(self, path: str = DEFAULT_WEIGHTS, min_conf: float = 0.7, agree: int = 3,
                 every_s: float = 0.5):
        self.model = BiLSTMModel(path)
        self.min_conf, self.agree, self.every_s = min_conf, agree, every_s
        self.buf: deque = deque()
        self.recent: deque = deque(maxlen=agree)
        self.last_run = -1e9
        self.probs: np.ndarray | None = None

    def reset(self):
        self.buf.clear(); self.recent.clear(); self.last_run = -1e9; self.probs = None

    def push(self, t: float, world) -> str | None:
        """Returns the decided exercise name ('squat', ...) or None while unsure."""
        self.buf.append((t, frame_features(world) if world is not None else None))
        window_s = self.model.seq_len / self.model.fps
        while self.buf and t - self.buf[0][0] > window_s + 1.0:
            self.buf.popleft()
        if t - self.last_run < self.every_s or t - self.buf[0][0] < window_s * 0.9:
            return self.current()
        self.last_run = t
        times = [b[0] for b in self.buf]; feats = [b[1] for b in self.buf]
        seq = resample_uniform(times, feats, self.model.fps)
        if seq is None or len(seq) < self.model.seq_len:
            return self.current()
        self.probs = self.model.predict_proba(seq[-self.model.seq_len:])
        k = int(self.probs.argmax())
        name = self.model.classes[k]
        self.recent.append(name if (self.probs[k] >= self.min_conf and name != "other") else None)
        return self.current()

    def current(self) -> str | None:
        if len(self.recent) == self.recent.maxlen and len(set(self.recent)) == 1:
            return self.recent[0]
        return None
