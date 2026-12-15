"""BiLSTM exercise classifier: model, augmentation, training and export (PyTorch).

Training happens in Colab; the app only needs the exported .npz file and numpy.
Needs ai.features (in Colab it is defined in an earlier notebook cell).
"""
from __future__ import annotations
import json
import numpy as np
import torch
import torch.nn as nn

try:
    from ai.features import (N_FEATURES, SEQ_LEN, SEQ_FPS, fixed_windows, mirror_features, rotate_y)
except ImportError:  # Colab
    pass


class ExerciseBiLSTM(nn.Module):
    def __init__(self, n_features: int = 42, hidden: int = 64, n_classes: int = 4, dropout: float = 0.3):
        super().__init__()
        self.lstm = nn.LSTM(n_features, hidden, batch_first=True, bidirectional=True)
        self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(2 * hidden, 32), nn.ReLU(),
                                  nn.Dropout(dropout), nn.Linear(32, n_classes))

    def forward(self, x):                       # x: (B, T, F), already normalised
        out, _ = self.lstm(x)                   # (B, T, 2H) forward + backward
        return self.head(out.mean(dim=1))       # average over time -> class scores


# ------------------------------------------------------------------ data
def sample_windows(seqs, labels, n, rng, augment, T=None):
    """Random 2 s windows from random videos. With augment: speed change, mirror, camera turn, noise."""
    T = T or SEQ_LEN
    X, y = [], []
    for _ in range(n):
        v = int(rng.integers(len(seqs)))
        seq = seqs[v]; L = len(seq)
        speed = rng.uniform(0.8, 1.25) if augment else 1.0
        span = (T - 1) * speed
        start = rng.uniform(0, max(L - 1 - span, 0))
        idx = np.clip(start + np.arange(T) * speed, 0, L - 1)
        i0 = np.floor(idx).astype(int); i1 = np.minimum(i0 + 1, L - 1); a = (idx - i0)[:, None]
        w = seq[i0] * (1 - a) + seq[i1] * a
        if augment:
            if rng.random() < 0.5:
                w = mirror_features(w)
            w = rotate_y(w, rng.uniform(-30, 30))
            w = w + rng.normal(0, 0.02, w.shape)
        X.append(w); y.append(labels[v])
    return np.asarray(X, dtype=np.float32), np.asarray(y, dtype=np.int64)


def eval_windows(seqs, labels, stride=5):
    """Fixed windows for every video: returns X, y, video_index."""
    X, y, vid = [], [], []
    for v, (s, l) in enumerate(zip(seqs, labels)):
        w = fixed_windows(s, SEQ_LEN, stride)
        X.append(w); y += [l] * len(w); vid += [v] * len(w)
    return np.concatenate(X).astype(np.float32), np.asarray(y), np.asarray(vid)


def predict_probs(model, X, mean, std, device="cpu", batch=512):
    model.eval(); out = []
    with torch.no_grad():
        for i in range(0, len(X), batch):
            xb = torch.from_numpy((X[i:i + batch] - mean) / std).float().to(device)
            out.append(torch.softmax(model(xb), dim=1).cpu().numpy())
    return np.concatenate(out)


def video_level(probs, vid, n_videos):
    """Average window probabilities of each video -> one prediction per video."""
    return np.stack([probs[vid == v].mean(axis=0) for v in range(n_videos)])


# ------------------------------------------------------------------ training
def train_bilstm(train_seqs, train_y, val_seqs, val_y, n_classes, epochs=60, patience=15,
                 windows_per_epoch=3000, lr=2e-3, seed=42, device="cpu", log=print):
    rng = np.random.default_rng(seed); torch.manual_seed(seed)
    allf = np.concatenate(train_seqs)
    mean, std = allf.mean(0).astype(np.float32), (allf.std(0) + 1e-6).astype(np.float32)

    model = ExerciseBiLSTM(allf.shape[1], 64, n_classes).to(device)
    counts = np.bincount(train_y, minlength=n_classes).astype(float)
    weights = torch.tensor(counts.sum() / (n_classes * np.maximum(counts, 1)), dtype=torch.float32, device=device)
    crit = nn.CrossEntropyLoss(weight=weights, label_smoothing=0.05)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    Xv, yv, vidv = eval_windows(val_seqs, val_y)
    hist = {"train_loss": [], "val_loss": [], "val_win_acc": [], "val_vid_acc": []}
    best, best_state, bad = (-1, 1e9), None, 0

    for ep in range(1, epochs + 1):
        model.train()
        X, y = sample_windows(train_seqs, train_y, windows_per_epoch, rng, augment=True)
        perm = rng.permutation(len(X)); tl = 0.0
        for i in range(0, len(X), 128):
            b = perm[i:i + 128]
            xb = torch.from_numpy((X[b] - mean) / std).float().to(device)
            yb = torch.from_numpy(y[b]).to(device)
            opt.zero_grad(); loss = crit(model(xb), yb); loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); tl += loss.item() * len(b)
        sched.step()

        pv = predict_probs(model, Xv, mean, std, device)
        vloss = float(-np.log(pv[np.arange(len(yv)), yv] + 1e-9).mean())
        win_acc = float((pv.argmax(1) == yv).mean())
        vid_acc = float((video_level(pv, vidv, len(val_seqs)).argmax(1) == np.asarray(val_y)).mean())
        for k, v in zip(hist, (tl / len(X), vloss, win_acc, vid_acc)):
            hist[k].append(v)
        score = (vid_acc, -vloss)
        tag = ""
        if score > best:
            best, bad, tag = score, 0, "  <- best"
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        else:
            bad += 1
        log(f"Epoch {ep:2d}/{epochs} | train loss {tl/len(X):.3f} | val loss {vloss:.3f} "
            f"| val window acc {win_acc*100:5.1f}% | val video acc {vid_acc*100:5.1f}%{tag}")
        if bad >= patience:
            log(f"Early stopping: no improvement for {patience} epochs."); break
    model.load_state_dict(best_state)
    return model, mean, std, hist


# ------------------------------------------------------------------ export for the app (numpy only)
def export_npz(model, mean, std, class_names, path):
    sd = {k: v.detach().cpu().numpy() for k, v in model.state_dict().items()}
    np.savez(path,
             w_ih_f=sd["lstm.weight_ih_l0"], w_hh_f=sd["lstm.weight_hh_l0"],
             b_f=sd["lstm.bias_ih_l0"] + sd["lstm.bias_hh_l0"],
             w_ih_r=sd["lstm.weight_ih_l0_reverse"], w_hh_r=sd["lstm.weight_hh_l0_reverse"],
             b_r=sd["lstm.bias_ih_l0_reverse"] + sd["lstm.bias_hh_l0_reverse"],
             fc1_w=sd["head.1.weight"], fc1_b=sd["head.1.bias"],
             fc2_w=sd["head.4.weight"], fc2_b=sd["head.4.bias"],
             mean=mean, std=std, classes=np.array(class_names), seq_len=SEQ_LEN, seq_fps=SEQ_FPS)
