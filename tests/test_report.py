"""Rep-by-rep details and suggestions."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.coach import rule_suggestions, suggestions   # noqa: E402
from ai.rep_counter import RepCounter                 # noqa: E402

c = RepCounter("squat", smooth=1)
t = 0.0
for angle in [170, 130, 90, 130, 170, 170, 140, 115, 140, 170]:   # a full rep, then a shallow one
    c.update({"knee": angle}, t)
    t += 0.5
a, b = c.results
assert a.issues == [] and b.issues == ["shallow_squat"], c.results
assert a.seconds == 1.5 and b.seconds == 1.5, (a.seconds, b.seconds)

reps = [{"n": r.number, "issues": r.issues, "seconds": r.seconds, "angle": round(r.min_angle)} for r in c.results]
lines = rule_suggestions(c.summary(), reps, previous=1)
assert lines[0].startswith("Rep 2:") and any("Last time" in x for x in lines), lines
assert rule_suggestions({"exercise": None, "reps": 0, "issues": {}}, [])[0].startswith("No complete rep")
os.environ.pop("LLM_API_KEY", None)
assert suggestions(c.summary(), reps)[1] == "rules"
print("all report tests passed")

# a curl lifted but not lowered when the video ends still counts; a squat at the bottom does not
for name, key, expected in (("biceps_curl", "elbow", 2), ("squat", "knee", 1)):
    c = RepCounter(name, smooth=1)
    for angle in [170, 100, 50, 100, 170, 100, 50, 90]:
        c.update({key: angle})
    c.finish()
    assert c.reps == expected, (name, c.reps)
    c.finish()
    assert c.reps == expected, "finish() must not count twice"
print("end-of-set tests passed")

# half reps: a dip that starts a rep but never reaches "down" is listed, but not counted
c = RepCounter("biceps_curl", smooth=1)
t = 0.0
for angle in [165, 140, 110, 100, 105, 140, 165, 165,      # half curl: only down to 100 degrees
              165, 120, 60, 55, 100, 160, 165,             # a full curl
              165, 160, 158, 165, 165]:                    # small wobble: not an attempt
    c.update({"elbow": angle}, t)
    t += 0.3
kinds = [k for k, _ in c.timeline]
assert c.reps == 1 and len(c.halves) == 1 and kinds == ["half", "rep"], (c.reps, c.halves, kinds)
s = c.summary()
assert s["issues"].get("half_rep") == 1 and s["form"] == "Needs Improvement", s
print("half rep tests passed")

# two exercises in one auto-detected set: both are kept
from ai.analyzer import FrameAnalyzer
import numpy as np
a = FrameAnalyzer("squat", hud=False)
a.detector.close()
a.auto = True
a.counter = RepCounter("squat", smooth=1)
t = 0.0
for angle in [170, 120, 80, 85, 120, 170] * 3:
    a.counter.update({"knee": angle, "body_line": 170}, t); t += 0.3
a._last_t = t
a._switch_to("biceps_curl", t)
a.counter = RepCounter("biceps_curl", smooth=1)
for angle in [165, 120, 60, 55, 100, 160] * 2:
    a.counter.update({"elbow": angle}, t); t += 0.3
a._last_t = t
segs = a.segments()
assert [s["exercise"] for s in segs] == ["squat", "biceps_curl"], [s["exercise"] for s in segs]
assert [s["summary"]["reps"] for s in segs] == [3, 2], [s["summary"]["reps"] for s in segs]
print("two-exercise tests passed")
