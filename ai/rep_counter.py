"""Rule-based repetition counter (UP -> DOWN -> UP = 1 rep) with form checks.

Thresholds are practical starting values from the joint-angle literature we
reviewed (Assignment 1/2). They are heuristics, not medical advice, and can be
tuned on real recordings.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field

EXERCISES = ("squat", "push_up", "biceps_curl")

# primary: which angle drives the rep.  down/up: hysteresis thresholds (degrees).
# good_depth: the rep is "full" if the minimum angle reached is <= this value.
CONFIG = {
    # squat uses the 3D knee angle: standing ~160 deg, bottom ~90 deg
    "squat":       {"primary": "knee",  "down": 120, "up": 150, "good_depth": 100},
    "push_up":     {"primary": "elbow", "down": 110, "up": 155, "good_depth": 100},
    "biceps_curl": {"primary": "elbow", "down": 80,  "up": 150, "good_depth": 60},
}
# one short coaching sentence for every form problem the counter can report
TIPS = {
    "shallow_squat": "go a little deeper on your squats, bringing your thighs close to parallel",
    "shallow_pushup": "lower your chest closer to the floor on each push-up",
    "hips_not_aligned": "keep your body in one straight line, without letting your hips sag or rise",
    "incomplete_curl": "curl the weight higher and squeeze at the top",
    "half_rep": "finish every rep: go all the way down and all the way back up",
}

BODY_LINE_MIN = 150  # push-up: shoulder-hip-ankle below this = hips sagging/piking
HALF_FRACTION = 0.4     # a dip this far (of the up-to-down range) that never reaches "down" is a half rep
MIN_ATTEMPT_S = 0.4     # shorter dips are jitter, not an attempt
PUSHUP_MIN_TILT = 45    # torso must be closer to lying than to standing
UPRIGHT_MAX_TILT = {"squat": 65, "biceps_curl": 45}


def wrong_posture(exercise: str, angles: dict) -> str | None:
    """A message if the body is not in a position where this exercise can be done, else None."""
    tilt = angles.get("torso_tilt")
    if exercise == "push_up":
        if tilt is None:
            return "Show your whole body: shoulders and hips must be visible."
        if tilt < PUSHUP_MIN_TILT or not angles.get("wrists_low", True):
            return "Get into push-up position: body flat, hands on the floor."
    else:
        if tilt is not None and tilt > UPRIGHT_MAX_TILT[exercise]:
            return "Stand upright to do this exercise."
        if exercise == "biceps_curl" and not angles.get("elbows_low", True):
            return "Keep your elbows down by your sides."
    return None


@dataclass
class RepResult:
    number: int
    min_angle: float
    min_body_line: float
    issues: list[str] = field(default_factory=list)
    seconds: float | None = None
    start: float | None = None      # seconds from the start of the set / video


class RepCounter:
    def __init__(self, exercise: str, smooth: int = 3):
        if exercise not in CONFIG:
            raise ValueError(f"Unknown exercise: {exercise}")
        self.exercise = exercise
        self.cfg = CONFIG[exercise]
        self.window = deque(maxlen=smooth)
        self.reset()

    def reset(self):
        self.reps = 0
        self.state = "UP"
        self.results: list[RepResult] = []
        self.halves: list[dict] = []     # movements that were started but not finished
        self.timeline: list[tuple] = []  # ("rep", RepResult) / ("half", dict) in the order they happened
        self.window.clear()
        self._new_cycle()

    def abort(self):
        """Forget a half-done rep (the body left the exercise position)."""
        self.state = "UP"
        self.window.clear()
        self._new_cycle()

    def _new_cycle(self):
        self._min_angle = float("inf")
        self._min_body = float("inf")
        self._start = None

    def update(self, angles: dict, t: float | None = None) -> RepResult | None:
        """Feed one frame's angles. Returns a RepResult when a rep just finished."""
        raw = angles.get(self.cfg["primary"])
        if raw is None or raw != raw:  # None or NaN
            return None
        self.window.append(raw)
        a = sum(self.window) / len(self.window)

        body = angles.get("body_line")
        if self.state == "UP" and a >= self.cfg["up"]:
            self._end_excursion(t)
        elif self._start is None:
            self._start = t          # the body started to move down
        if self.state == "DOWN" or a < self.cfg["up"]:
            self._min_angle = min(self._min_angle, a)
            if body is not None and body == body:
                self._min_body = min(self._min_body, body)

        if self.state == "UP" and a < self.cfg["down"]:
            self.state = "DOWN"
        elif self.state == "DOWN" and a > self.cfg["up"]:
            self.state = "UP"
            self.reps += 1
            res = RepResult(self.reps, self._min_angle, self._min_body, start=self._start)
            if t is not None and self._start is not None:
                res.seconds = round(t - self._start, 1)
            res.issues = self._check_form(res)
            self.results.append(res)
            self.timeline.append(("rep", res))
            self._new_cycle()
            return res
        return None

    def _end_excursion(self, t: float | None):
        """The body is back at the start without having gone down far enough: a half rep, if the dip was real."""
        up, down = self.cfg["up"], self.cfg["down"]
        if (self._start is not None and t is not None and t - self._start >= MIN_ATTEMPT_S
                and self._min_angle < up - HALF_FRACTION * (up - down)):
            half = {"i": len(self.halves), "start": self._start, "seconds": round(t - self._start, 1),
                    "min_angle": self._min_angle}
            self.halves.append(half)
            self.timeline.append(("half", half))
        self._new_cycle()

    def finish(self) -> RepResult | None:
        """Call when the set ends. A curl that was lifted but not yet lowered still counts:
        the work of a curl is the way up. A squat or push-up still at the bottom does not."""
        if self.exercise != "biceps_curl" or self.state != "DOWN":
            return None
        self.state = "UP"
        self.reps += 1
        res = RepResult(self.reps, self._min_angle, self._min_body, start=self._start)
        res.issues = self._check_form(res)
        self.results.append(res)
        self.timeline.append(("rep", res))
        self._new_cycle()
        return res

    def _check_form(self, r: RepResult) -> list[str]:
        issues = []
        if r.min_angle > self.cfg["good_depth"]:
            issues.append({"squat": "shallow_squat", "push_up": "shallow_pushup",
                           "biceps_curl": "incomplete_curl"}[self.exercise])
        if self.exercise == "push_up" and r.min_body_line < BODY_LINE_MIN:
            issues.append("hips_not_aligned")
        return issues

    def summary(self) -> dict:
        """Compact session summary: what we give to the feedback layer."""
        counts: dict[str, int] = {}
        for r in self.results:
            for i in r.issues:
                counts[i] = counts.get(i, 0) + 1
        if self.halves:
            counts["half_rep"] = len(self.halves)
        bad_reps = sum(1 for r in self.results if r.issues) + len(self.halves)
        form = "Good" if self.reps and bad_reps / (self.reps + len(self.halves)) <= 0.25 else "Needs Improvement"
        if not self.reps:
            form = "No reps yet"
        return {"exercise": self.exercise, "reps": self.reps, "form": form, "issues": counts}
