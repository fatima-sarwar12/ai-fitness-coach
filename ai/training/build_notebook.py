"""Generates ai/training/Train_Exercise_BiLSTM.ipynb (Colab) from the project's own source files.

python ai/training/build_notebook.py
The feature / extraction / model code is pasted from ai/features.py, ai/training/extract.py and
ai/training/bilstm.py, so Colab trains with exactly the code the app uses.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
cells, NAMED = [], {}


def md(text):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)})


def code(text, name=None):
    text = text.strip("\n")
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                  "source": text.splitlines(keepends=True)})
    if name:
        NAMED[name] = text


def read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8").read()


md(r'''
# AI Fitness Coach: BiLSTM Exercise Recognition (final project)

**Course:** Artificial Intelligence | **Instructor:** Mam Saba Ramzan | **BSCS 5F**

This notebook trains the **BiLSTM that recognises the exercise automatically** in our AI Fitness Coach (the design from Assignment 1):

```
video → MediaPipe BlazePose → 33 body landmarks → 42 features per frame → 30 frames (2 s) → BiLSTM → squat / push-up / biceps curl / other
```

- **Same dataset and same train/val/test split** as Assignments 3 and 4 for our 3 exercises (seed 42).
- A 4th class, **other**, is built from the dataset's remaining exercises, so the app can say "this is not one of my exercises" instead of always guessing one of three.
- The model is tiny (~60 thousand parameters) and trains in a minute. Most of the time goes into reading the videos with MediaPipe (about 15–30 minutes).

### How to run
1. Any runtime works (a GPU is **not** needed). Run the cells **one by one, top to bottom**.
2. If Colab asks you to **restart the session** after installing libraries, do it (Runtime → Restart session), then continue from Step 3.
3. At the end, download the zip (last step) and put `exercise_bilstm.npz` into the project's `ai/models` folder.
''')

md("## Step 1: Install libraries")
code(r'''
!pip install -q -U kaggle mediapipe
import mediapipe as mp, cv2, numpy as np, torch
print("mediapipe", mp.__version__, "| opencv", cv2.__version__, "| numpy", np.__version__, "| torch", torch.__version__)
''', "install")

md("## Step 2: Folders")
code(r'''
import os
USE_DRIVE = False   # True = save in Google Drive instead of /content
PROJECT_DIR = '/content/drive/MyDrive/AI_FinalProject' if USE_DRIVE else '/content/AI_FinalProject'
if USE_DRIVE:
    from google.colab import drive
    drive.mount('/content/drive')
DATA_DIR, CACHE_DIR, FIG_DIR = '/content/data', '/content/cache_final', f'{PROJECT_DIR}/figures'
for d in (PROJECT_DIR, DATA_DIR, CACHE_DIR, FIG_DIR):
    os.makedirs(d, exist_ok=True)
print("Project folder:", PROJECT_DIR)
''', "folders")

md("## Step 3: Kaggle API key\nType `n` and paste your Kaggle token (it is hidden), exactly as in Assignment 4. Never share the token with anyone.")
code(r'''
import shutil, getpass
os.makedirs('/root/.kaggle', exist_ok=True)
choice = input("Do you have a kaggle.json file? (y = upload file / n = paste token): ").strip().lower()
if choice.startswith('y'):
    from google.colab import files
    uploaded = files.upload()
    name = next(iter(uploaded))
    shutil.move(name, '/root/.kaggle/kaggle.json'); os.chmod('/root/.kaggle/kaggle.json', 0o600)
else:
    os.environ['KAGGLE_API_TOKEN'] = getpass.getpass("Paste your Kaggle API token: ").strip()
print("Kaggle key ready ✅")
''', "kaggle")

md("## Step 4: Download the dataset and the MediaPipe pose model")
code(r'''
import subprocess, urllib.request
DATASET = 'hasyimabdillah/workoutfitness-video'
if not any(os.scandir(DATA_DIR)):
    print("Downloading dataset... please wait (5-10 minutes)")
    r = subprocess.run(['kaggle', 'datasets', 'download', '-d', DATASET, '-p', DATA_DIR, '--unzip'],
                       capture_output=True, text=True)
    print(r.stdout[-800:])
    if r.returncode != 0:
        print(r.stderr[-1500:]); raise RuntimeError("Download failed - check the Kaggle key (Step 3).")

POSE_MODEL = f'{PROJECT_DIR}/pose_landmarker_lite.task'
if not os.path.exists(POSE_MODEL):
    urllib.request.urlretrieve('https://storage.googleapis.com/mediapipe-models/pose_landmarker/'
                               'pose_landmarker_lite/float16/latest/pose_landmarker_lite.task', POSE_MODEL)
print("Dataset ready ✅   Pose model:", round(os.path.getsize(POSE_MODEL) / 1e6, 1), "MB")
''', "download")

md("## Step 5: Our code (pasted from the project files, so training and the app use identical code)\n### 5a: Features per frame")
code(read("ai/features.py"), "features")
md("### 5b: Video → feature sequence (MediaPipe)")
code(read("ai/training/extract.py"), "extract")
md("### 5c: BiLSTM model, augmentation, training and export")
code(read("ai/training/bilstm.py"), "bilstm")

md(r'''
## Step 6: Choose the classes
- `squat`, `push_up`, `biceps_curl`: the same 3 exercises as before.
- `other`: a few videos from **each of the dataset's other exercises** (bench press, deadlift, ...). It teaches the model what "not our exercise" looks like.
''')
code(r'''
VIDEO_EXT = ('.mp4', '.avi', '.mov', '.mkv', '.webm', '.m4v')
OTHER_PER_FOLDER = 3
def norm(s):
    return ''.join(c for c in s.lower() if c.isalnum())

folders = {}
for root, dirs, files_ in os.walk(DATA_DIR):
    vids = sorted(f for f in files_ if f.lower().endswith(VIDEO_EXT))
    if vids:
        folders[root] = vids
print(f"Exercise folders in the dataset: {len(folders)}")

TARGETS = {
    'squat':       ['squat', 'squats'],
    'push_up':     ['pushup', 'pushups'],
    'biceps_curl': ['barbellbicepscurl', 'bicepscurl', 'bicepcurl'],
}
selected = {}
for cls, names in TARGETS.items():
    match = [p for p in folders if norm(os.path.basename(p)) in names] or \
            [p for p in folders if names[0] in norm(os.path.basename(p))]
    if not match:
        raise ValueError(f"Folder for '{cls}' not found.")
    selected[cls] = match[0]
other_folders = sorted(p for p in folders if p not in selected.values())
for cls, path in selected.items():
    print(f"  {cls:12s} <- '{os.path.basename(path)}'  ({len(folders[path])} videos)")
print(f"  other        <- {len(other_folders)} remaining exercises, up to {OTHER_PER_FOLDER} videos each")
''', "select")

md(r'''
## Step 7: Split by video (70 / 15 / 15)
The 3 exercises use **the same code and seed (42) as Assignments 3 and 4**, so the split is identical and the test videos are the same 23.
We split **by video, never by window**: all windows of one video stay in the same set, so the test score is not inflated by near-identical neighbouring windows.
''')
code(r'''
import random, numpy as np, pandas as pd
from sklearn.model_selection import train_test_split
SEED = 42
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)

CLASS_NAMES = list(TARGETS.keys()) + ['other']
label2id = {c: i for i, c in enumerate(CLASS_NAMES)}
paths, labels = [], []
for cls, folder in selected.items():
    for f in folders[folder]:
        paths.append(os.path.join(folder, f)); labels.append(label2id[cls])
tr_p, tmp_p, tr_y, tmp_y = train_test_split(paths, labels, test_size=0.30, stratify=labels, random_state=SEED)
va_p, te_p, va_y, te_y   = train_test_split(tmp_p, tmp_y, test_size=0.50, stratify=tmp_y, random_state=SEED)

# class "other": a few videos from every remaining exercise, split by video
rnd = random.Random(SEED)
other = []
for folder in other_folders:
    vids = list(folders[folder]); rnd.shuffle(vids)
    other += [os.path.join(folder, v) for v in vids[:OTHER_PER_FOLDER]]
rnd.shuffle(other)
n_tr, n_va = int(0.70 * len(other)), int(0.15 * len(other))
O = label2id['other']
tr_p += other[:n_tr];            tr_y += [O] * n_tr
va_p += other[n_tr:n_tr + n_va]; va_y += [O] * n_va
te_p += other[n_tr + n_va:];     te_y += [O] * (len(other) - n_tr - n_va)

split_table = pd.DataFrame({'Train': np.bincount(tr_y, minlength=4), 'Validation': np.bincount(va_y, minlength=4),
                            'Test': np.bincount(te_y, minlength=4)}, index=CLASS_NAMES)
split_table.loc['Total'] = split_table.sum()
print(split_table)
''', "split")

md("## Step 8: Read every video and keep its pose features\nThe slow step (15-30 minutes). The result is cached, so running it again is instant.")
code(r'''
import pickle, time
from tqdm.auto import tqdm
CACHE = f'{CACHE_DIR}/features.pkl'

def extract_all(paths, ys, name):
    seqs, yy, failed = [], [], 0
    for p, y in zip(tqdm(paths, desc=name), ys):
        s = extract_video(p, POSE_MODEL)
        if s is None:
            failed += 1
        else:
            seqs.append(s); yy.append(y)
    return seqs, yy, failed

if os.path.exists(CACHE):
    tr_seqs, tr_yy, va_seqs, va_yy, te_seqs, te_yy = pickle.load(open(CACHE, 'rb'))
    print("Loaded features from cache.")
else:
    t0 = time.time()
    tr_seqs, tr_yy, f1 = extract_all(tr_p, tr_y, 'train')
    va_seqs, va_yy, f2 = extract_all(va_p, va_y, 'val')
    te_seqs, te_yy, f3 = extract_all(te_p, te_y, 'test')
    pickle.dump((tr_seqs, tr_yy, va_seqs, va_yy, te_seqs, te_yy), open(CACHE, 'wb'))
    print(f"Done in {(time.time()-t0)/60:.1f} min. Videos without a usable pose (skipped): train {f1}, val {f2}, test {f3}")

print("Videos used -> train:", len(tr_seqs), " val:", len(va_seqs), " test:", len(te_seqs))
print("Frames per video (median, 15 fps):", int(np.median([len(s) for s in tr_seqs])), " features per frame:", tr_seqs[0].shape[1])
''', "extract_all")

md(r'''
## Step 9: Train the BiLSTM
Each epoch draws 3000 random 2-second windows from the training videos with **augmentation**: speed change (0.8-1.25x), left-right mirror, turning the body ±30° (a different camera angle) and small noise.
Validation uses fixed windows of the validation videos. The best epoch is chosen by **video-level** validation accuracy.
''')
code(r'''
device = 'cuda' if torch.cuda.is_available() else 'cpu'
t0 = time.time()
model, mean, std, hist = train_bilstm(tr_seqs, tr_yy, va_seqs, va_yy, len(CLASS_NAMES), epochs=60, patience=15,
                                      windows_per_epoch=3000, device=device)
n_params = sum(p.numel() for p in model.parameters())
print(f"\nTraining finished in {(time.time()-t0)/60:.1f} min on {device}.  Parameters: {n_params:,}")
print(f"Best validation video accuracy: {max(hist['val_vid_acc'])*100:.1f}%")
''', "train")

md("## Step 10: Training curves")
code(r'''
import matplotlib.pyplot as plt
ep = range(1, len(hist['train_loss']) + 1)
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
ax[0].plot(ep, hist['train_loss'], label='train'); ax[0].plot(ep, hist['val_loss'], label='validation')
ax[0].set_title('Loss per epoch'); ax[0].set_xlabel('epoch'); ax[0].legend()
ax[1].plot(ep, [a*100 for a in hist['val_win_acc']], label='validation (windows)')
ax[1].plot(ep, [a*100 for a in hist['val_vid_acc']], label='validation (videos)')
ax[1].set_title('Accuracy per epoch (%)'); ax[1].set_xlabel('epoch'); ax[1].legend()
plt.tight_layout(); plt.savefig(f'{FIG_DIR}/training_curves.png', dpi=130); plt.show()
''', "curves")

md(r'''
## Step 11: Final test (hidden test videos, used once)
Two scores: **windows** (every 2-second piece) and **videos** (average of a video's windows, which is what matters for recognising an exercise).
We also report the 3 exercises alone, on the **same 23 test videos as Assignments 3 and 4**.
''')
code(r'''
from sklearn.metrics import classification_report, confusion_matrix, ConfusionMatrixDisplay
Xt, yt, vidt = eval_windows(te_seqs, te_yy)
pt = predict_probs(model, Xt, mean, std, device)
te_yy_arr = np.array(te_yy)
vp = video_level(pt, vidt, len(te_seqs)); vpred = vp.argmax(1)

win_acc = float((pt.argmax(1) == yt).mean())
vid_acc = float((vpred == te_yy_arr).mean())
m3 = te_yy_arr < 3
acc3 = float((vpred[m3] == te_yy_arr[m3]).mean())
print(f"Test accuracy - windows: {win_acc*100:.2f}%  ({len(yt)} windows)")
print(f"Test accuracy - videos (4 classes): {vid_acc*100:.2f}%  ({len(te_seqs)} videos)")
print(f"Test accuracy - squat/push-up/curl videos only: {acc3*100:.2f}%  ({int(m3.sum())} videos, same as Assignments 3-4)\n")
print(classification_report(te_yy_arr, vpred, labels=range(4), target_names=CLASS_NAMES, digits=4, zero_division=0))
fig, ax = plt.subplots(figsize=(5.5, 5))
ConfusionMatrixDisplay(confusion_matrix(te_yy_arr, vpred, labels=range(4)), display_labels=CLASS_NAMES).plot(
    ax=ax, cmap='Greens', colorbar=False)
plt.title('Confusion matrix (test videos)'); plt.tight_layout()
plt.savefig(f'{FIG_DIR}/confusion_matrix.png', dpi=130); plt.show()
''', "test")

md("## Step 12: Robustness check: what if the camera is at another angle, or the person is mirrored?")
code(r'''
def video_acc_on(transform):
    X2 = transform(Xt)
    p2 = predict_probs(model, X2, mean, std, device)
    return float((video_level(p2, vidt, len(te_seqs)).argmax(1) == te_yy_arr).mean())

rob = {
    'original': vid_acc,
    'mirrored (left-right)': video_acc_on(mirror_features),
    'camera turned +30°': video_acc_on(lambda x: rotate_y(x, 30)),
    'camera turned -30°': video_acc_on(lambda x: rotate_y(x, -30)),
    'camera turned +60°': video_acc_on(lambda x: rotate_y(x, 60)),
}
for k, v in rob.items():
    print(f"{k:24s} video accuracy {v*100:5.1f}%")
''', "robust")

md("## Step 13: Save the model for the app and download everything")
code(r'''
import json, zipfile
OUT_NPZ = f'{PROJECT_DIR}/exercise_bilstm.npz'
export_npz(model, mean, std, CLASS_NAMES, OUT_NPZ)
metrics = {'classes': CLASS_NAMES, 'parameters': int(n_params), 'seq_len': SEQ_LEN, 'seq_fps': SEQ_FPS,
           'test_window_acc': win_acc, 'test_video_acc_4class': vid_acc, 'test_video_acc_3_exercises': acc3,
           'best_val_video_acc': max(hist['val_vid_acc']), 'epochs_run': len(hist['train_loss']),
           'videos': {'train': len(tr_seqs), 'val': len(va_seqs), 'test': len(te_seqs)}, 'robustness': rob}
json.dump(metrics, open(f'{PROJECT_DIR}/metrics.json', 'w'), indent=2)
json.dump(hist, open(f'{PROJECT_DIR}/history.json', 'w'))
print("Saved exercise_bilstm.npz:", round(os.path.getsize(OUT_NPZ) / 1024, 1), "KB")
print(json.dumps(metrics, indent=2))

ZIP = os.path.join(os.path.dirname(PROJECT_DIR), 'AI_FinalProject_results.zip')
with zipfile.ZipFile(ZIP, 'w', zipfile.ZIP_DEFLATED) as z:
    for root, _, fs in os.walk(PROJECT_DIR):
        for f in fs:
            if f.endswith('.task'):
                continue          # do not zip the 6 MB pose model
            full = os.path.join(root, f); z.write(full, os.path.relpath(full, PROJECT_DIR))
try:
    from google.colab import files
    files.download(ZIP)
except Exception:
    print("Download the zip from the Files panel:", ZIP)
print("\nNext: unzip it, copy exercise_bilstm.npz into Project_AI/ai/models/ and restart the app.")
''', "export")

nb = {"cells": cells, "metadata": {"colab": {"provenance": []}, "kernelspec": {"name": "python3", "display_name": "Python 3"},
                                   "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
out = os.path.join(HERE, "Train_Exercise_BiLSTM.ipynb")
json.dump(nb, open(out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("wrote", out, "-", len(cells), "cells")
