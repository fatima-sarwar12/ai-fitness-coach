"""Analyze a whole video file. Shared by the Streamlit page and the command-line test."""
from __future__ import annotations
import queue
import threading
from typing import Callable
import cv2
from .analyzer import FrameAnalyzer

_END = object()


def _read_frames(cap, max_width: int, stride: int, out: queue.Queue, stop: threading.Event):
    """Decodes and shrinks frames in a second thread, so that reading the next frame
    overlaps with the pose work on the current one (big 4K videos decode slowly)."""
    i = 0
    try:
        while not stop.is_set():
            if i % stride:   # skipped frame: only move on, no pose work
                if not cap.grab():
                    break
                i += 1
                continue
            ok, frame = cap.read()
            if not ok:
                break
            h, w = frame.shape[:2]
            if w > max_width:
                frame = cv2.resize(frame, (max_width, int(h * max_width / w)))
            while not stop.is_set():
                try:
                    out.put((i, frame), timeout=0.2)
                    break
                except queue.Full:
                    pass
            i += 1
    finally:
        out.put(_END)
        out.put(i)   # frames seen, for the length of the video


def analyze_video(path: str, exercise: str, max_width: int = 640,
                  on_frame: Callable | None = None, exercise_detector=None, hud: bool = True,
                  stride: int = 1) -> FrameAnalyzer:
    """Runs pose -> reps -> form on every frame (`stride` 2: every 2nd frame, about twice as fast
    but a rep that only just reaches its depth can be missed).

    on_frame(frame, info, index, total) is called per frame (for drawing / progress bars).
    Returns the analyzer; read results from analyzer.counter.summary().
    """
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise ValueError("Could not open the video file.")
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    analyzer = FrameAnalyzer(exercise, exercise_detector=exercise_detector, hud=hud)
    analyzer.set_stride(stride)
    frames: queue.Queue = queue.Queue(maxsize=6)
    stop = threading.Event()
    reader = threading.Thread(target=_read_frames, args=(cap, max_width, stride, frames, stop), daemon=True)
    reader.start()
    seen = 0
    try:
        while True:
            item = frames.get()
            if item is _END:
                seen = frames.get()
                break
            i, frame = item
            frame, info = analyzer.process(frame, ts_ms=int(i / fps * 1000))
            if on_frame:
                on_frame(frame, info, i, total)
    finally:
        stop.set()
        while reader.is_alive():   # let a reader that is waiting on a full queue finish
            try:
                frames.get(timeout=0.1)
            except queue.Empty:
                pass
        reader.join()
        cap.release()
        analyzer.detector.close()
    analyzer.fixed_duration = seen / fps
    analyzer.finish()
    return analyzer
