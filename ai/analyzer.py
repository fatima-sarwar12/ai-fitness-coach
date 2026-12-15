"""FrameAnalyzer: one object that turns video frames into reps + form messages.

Used by both the uploaded-video mode and the live-webcam mode of the app.

exercise="auto": our BiLSTM watches the first seconds of movement and decides which exercise
is being done. Until it is sure, frames are only collected; once it decides, the collected
frames are replayed through the new rep counter so the first reps are not lost.
"""
from __future__ import annotations
import base64
import time
from collections import deque
import cv2
import numpy as np
from .pose import PoseDetector, draw_skeleton
from .geometry import body_angles
from .rep_counter import RepCounter, wrong_posture, TIPS

AUTO = "auto"
MIN_VISIBILITY = 0.5
MSG_FRAMES = 45        # how long a per-rep message stays on screen
MAX_PENDING = 600      # frames kept while the exercise is still unknown
REPLAY_S = 5.0         # when the exercise changes mid-set, the last seconds are counted for the new one
BAD_FRAMES = 4         # this many wrong-position frames in a row cancel a half-done rep
MAX_PHOTOS = 12   # pictures kept per set; clean reps only use the first 8 places, so problems always fit
CLEAN_PHOTOS = 8         # pictures kept of reps that had a form problem
PHOTO_SIZE = 360       # longest side of such a picture


def small_jpeg(img) -> bytes:
    k = min(1.0, PHOTO_SIZE / max(img.shape[:2]))
    ok, buf = cv2.imencode(".jpg", cv2.resize(img, None, fx=k, fy=k), [cv2.IMWRITE_JPEG_QUALITY, 75])
    return buf.tobytes() if ok else b""


class FrameAnalyzer:
    def __init__(self, exercise: str = "squat", exercise_detector=None, hud: bool = True):
        self.detector = PoseDetector()
        self.exercise_detector = exercise_detector
        self.hud = hud  # False: only the skeleton is drawn, the page shows the text itself
        self.msg, self.msg_ttl, self.msg_ok = "", 0, True
        self.started = time.time()
        self.fixed_duration = None  # set for video files (frames / fps); live sessions use the clock
        self.smooth = 3   # frames averaged per angle; a video read with gaps uses fewer (see set_stride)
        self._pending: list = []
        self._recent: deque = deque(maxlen=200)   # (angles, time) of the latest frames, to replay after a switch
        self._set_mode(exercise)

    # ------------------------------------------------------------ mode handling
    def _set_mode(self, exercise: str):
        self.auto = exercise == AUTO
        if self.auto:
            if self.exercise_detector is None:
                from .classifier import ExerciseDetector  # raises FileNotFoundError if not trained yet
                self.exercise_detector = ExerciseDetector()
            self.exercise_detector.reset()
            self.counter, self.exercise = None, None
        else:
            self.counter, self.exercise = RepCounter(exercise, smooth=self.smooth), exercise
        self._pending.clear()
        self._recent.clear()
        self.parked: list[dict] = []   # earlier exercises of this set (auto mode: the user changed exercise)
        self._seg_start = 0.0
        self._last_t = 0.0
        self._bad = 0
        self._photos: dict[int, bytes] = {}        # form-problem rep number -> picture
        self._half_photos: dict[int, bytes] = {}   # half rep index -> picture
        self._half_seen = 0
        self._low = (float("inf"), None)   # deepest point of the current rep: (angle, picture)
        self.msg, self.msg_ttl = "", 0

    def set_stride(self, stride: int):
        """The video is read every stride-th frame, so each frame covers more time: smooth less."""
        self.smooth = max(1, round(3 / stride))
        if self.counter is not None:
            self.counter.window = deque(maxlen=self.smooth)

    @property
    def duration_s(self) -> float:
        return self.fixed_duration if self.fixed_duration is not None else time.time() - self.started

    def set_exercise(self, exercise: str):
        """Safe to call every rerun: does nothing unless the choice really changed."""
        if exercise == AUTO and self.auto:
            return
        if exercise != AUTO and not self.auto and exercise == self.exercise:
            return
        self._set_mode(exercise)
        self.started = time.time()

    def reset(self):
        self._set_mode(AUTO if self.auto else self.exercise)
        self.started = time.time()

    def summary(self) -> dict:
        if self.counter is None:
            return {"exercise": None, "reps": 0, "form": "No reps yet", "issues": {}}
        return self.counter.summary()

    def finish(self):
        """The set or video is over: count a curl that was not lowered yet."""
        if self.counter is None:
            return
        res = self.counter.finish()
        if res:
            self._keep_photo(res)

    def segments(self) -> list[dict]:
        """Every exercise done in this set, in order: {exercise, summary, report, duration_s}.
        Normally one; more when the user changed exercise during an auto-detected set."""
        out = [{"exercise": s["exercise"], "summary": s["counter"].summary(),
                "report": self._report_of(s["counter"], s["photos"], s["half_photos"]),
                "duration_s": s["end"] - s["start"]} for s in self.parked]
        c = self.counter
        if c is not None and (c.reps or c.halves or not out):
            out.append({"exercise": self.exercise, "summary": c.summary(), "report": self.report(),
                        "duration_s": max(0.0, self._last_t - self._seg_start) if len(out) else self.duration_s})
        return out

    def _switch_to(self, name: str, t: float):
        """The user moved on to another exercise: keep the finished one and start counting the new one."""
        old = self.counter
        if old.reps or old.halves:
            self.finish()
            self.parked.append({"exercise": self.exercise, "counter": old, "photos": self._photos,
                                "half_photos": self._half_photos, "start": self._seg_start, "end": self._last_t})
        replay = [(a, ts) for a, ts in self._recent if ts >= t - REPLAY_S]
        self.exercise, self.counter = name, RepCounter(name, smooth=self.smooth)
        self._photos, self._half_photos, self._half_seen = {}, {}, 0
        self._low = (float("inf"), None)
        self._bad = 0
        self._seg_start = replay[0][1] if replay else t
        for a, ts in replay:
            self._feed(a, {}, ts, None)

    def _keep_photo(self, res):
        shot = self._low[1]
        room = MAX_PHOTOS if res.issues else CLEAN_PHOTOS
        if shot is not None and len(self._photos) + len(self._half_photos) < room:
            self._photos[res.number] = shot if isinstance(shot, bytes) else small_jpeg(shot)
        self._low = (float("inf"), None)

    def report(self) -> list[dict]:
        return self._report_of(self.counter, self._photos, self._half_photos)

    def _report_of(self, counter, photos: dict, half_photos: dict) -> list[dict]:
        """Every attempt in the order it happened: a full rep (ok / bad form) or a half rep.

        start / seconds are measured from the start of the set or video. `target` is the angle a
        full rep has to reach (smaller = deeper). Reps with a problem come with a picture."""
        if counter is None:
            return []
        target = counter.cfg["good_depth"]
        out = []
        for n, (kind, item) in enumerate(counter.timeline, 1):
            if kind == "rep":
                issues, photo = item.issues, photos.get(item.number)
                start, seconds, angle = item.start, item.seconds, item.min_angle
            else:
                issues, photo = ["half_rep"], half_photos.get(item["i"])
                start, seconds, angle = item["start"], item["seconds"], item["min_angle"]
            out.append({"n": n, "kind": "half" if kind == "half" else "bad" if issues else "ok",
                        "issues": issues, "tips": [TIPS[i] for i in issues], "angle": round(angle),
                        "target": target, "start": None if start is None else round(start, 1),
                        "seconds": seconds, "image": base64.b64encode(photo).decode() if photo else None})
        return out
    # ------------------------------------------------------------ per frame
    def process(self, bgr: np.ndarray, ts_ms: int | None = None):
        """Returns (annotated_frame, info). `bgr` is modified in place."""
        info = {"person": False, "angle": None, "warning": "", "detecting": False}
        t = ts_ms / 1000.0 if ts_ms is not None else time.time() - self.started
        lm = self.detector.detect(bgr, ts_ms)
        world = self.detector.last_world
        if lm is None:
            info["warning"] = "No person detected. Stand in view of the camera."
            if self.auto:
                self.exercise_detector.push(t, None)
        else:
            info["person"] = True
            ang = body_angles(lm, world)
            draw_skeleton(bgr, lm)
            locked_now = False
            if self.auto and self.counter is None:
                name = self.exercise_detector.push(t, world)
                self._pending.append((ang, t, small_jpeg(bgr)))
                del self._pending[:-MAX_PENDING]
                if name:
                    self._lock(name)   # replays all pending frames, including this one
                    locked_now = True
                else:
                    info["detecting"] = True
            elif self.auto:
                # keep watching: a different exercise, decided with the same care as the first, starts a new part
                name = self.exercise_detector.push(t, world)
                self._recent.append((ang, t))
                if name and name != self.exercise and self.counter.state == "UP":
                    self._switch_to(name, t)
                    locked_now = True
            if self.counter is not None and not locked_now:
                self._feed(ang, info, t, bgr)
            self._last_t = t
        if self.hud:
            self._overlay(bgr, info)
        info.update(reps=self.counter.reps if self.counter else 0, state=self.counter.state if self.counter else "", exercise=self.exercise)
        return bgr, info

    def _lock(self, name: str):
        self.exercise, self.counter = name, RepCounter(name, smooth=self.smooth)
        pending, self._pending = self._pending, []
        self._seg_start = pending[0][1] if pending else 0.0
        for a, t, picture in pending:
            self._feed(a, {}, t, picture)

    def _feed(self, ang: dict, info: dict, t: float, picture):
        """`picture` is the current frame, or its JPEG bytes when replaying stored frames."""
        primary = self.counter.cfg["primary"]
        if ang["vis_" + primary] < MIN_VISIBILITY:
            need = "legs" if primary == "knee" else "arms"
            info["warning"] = f"Keep your {need} in view of the camera."
            return
        problem = wrong_posture(self.exercise, ang)
        if problem:
            # nothing is counted outside the exercise position; one jittery frame does not cancel a rep
            self._bad += 1
            if self._bad >= BAD_FRAMES:
                self.counter.abort()
                self._low = (float("inf"), None)
                info["warning"] = problem
            return
        self._bad = 0
        info["angle"] = ang[primary]
        ang = dict(ang)
        if ang["vis_body"] < MIN_VISIBILITY:  # hips/ankles not seen: skip body-line check
            ang["body_line"] = None
        res = self.counter.update(ang, t)
        if len(self.counter.halves) > self._half_seen:
            self._half_seen = len(self.counter.halves)
            shot = self._low[1]
            if shot is not None and len(self._photos) + len(self._half_photos) < MAX_PHOTOS:
                self._half_photos[self.counter.halves[-1]["i"]] = shot if isinstance(shot, bytes) else small_jpeg(shot)
            self._low = (float("inf"), None)
        low = self.counter._min_angle
        if not res and low < self._low[0]:
            self._low = (low, picture if picture is None or isinstance(picture, bytes) else picture.copy())
        if res:
            self._keep_photo(res)
            if res.issues:
                self.msg, self.msg_ok = TIPS[res.issues[0]].capitalize(), False
            else:
                self.msg, self.msg_ok = "Good rep!", True
            self.msg_ttl = MSG_FRAMES

    # ------------------------------------------------------------ drawing
    def _overlay(self, img, info):
        h, w = img.shape[:2]
        cv2.rectangle(img, (0, 0), (w, 58), (30, 30, 30), -1)
        title = self.exercise.replace("_", " ").upper() if self.exercise else "DETECTING..."
        if self.auto and self.exercise:
            title += " (auto)"
        cv2.putText(img, title, (12, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        if self.counter is not None:
            cv2.putText(img, f"REPS: {self.counter.reps}", (w // 2 - 20, 38),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (100, 230, 120), 2)
            cv2.putText(img, self.counter.state, (w - 110, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 190, 255), 2)
        if info["warning"]:
            cv2.putText(img, info["warning"], (12, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        elif info.get("detecting"):
            cv2.putText(img, "Start exercising: I am detecting which one it is...", (12, h - 16),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 255), 2)
        elif self.msg_ttl > 0:
            self.msg_ttl -= 1
            color = (100, 230, 120) if self.msg_ok else (0, 140, 255)
            cv2.putText(img, self.msg, (12, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2)
