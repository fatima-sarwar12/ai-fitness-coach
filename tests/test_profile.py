"""Profiles, login, streaks and tasks. Run: python tests/test_profile.py  (uses a temporary database)"""
import os
import sys
import tempfile
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend import database as db, database as profile

TEST_PIN, WRONG_PIN = "2468", "1111"   # throw-away values for this test only
path = os.path.join(tempfile.mkdtemp(), "t.db")


def fails(fn, *args):
    try:
        fn(*args)
    except profile.ProfileError:
        return True
    return False


# guest history moves into a new profile with the same name
guest = db.get_or_create_user("Test Student", path)
db.save_session(guest, {"exercise": "squat", "reps": 5, "form": "Good", "issues": {}}, path=path)
assert not profile.has_profile("test student", path)
made = profile.create_profile("Test Student", TEST_PIN, path)
assert made["moved"] == 1 and profile.has_profile("TEST STUDENT", path)
assert fails(profile.create_profile, "Test Student", TEST_PIN, path)
assert fails(profile.create_profile, "Guest", TEST_PIN, path)
assert fails(profile.create_profile, "Someone", "12", path)

user = profile.user_from_token(made["token"], path)
assert user["id"] == guest and profile.user_from_token("nonsense", path) is None
assert user["pin_hash"] != TEST_PIN
assert fails(profile.login, "Test Student", WRONG_PIN, path)
token = profile.login("test student", TEST_PIN, path)["token"]
profile.logout(token, path)
assert profile.user_from_token(token, path) is None

profile.set_goals(guest, 10, 9, path)
d = profile.dashboard(profile.user_from_token(made["token"], path), path)
assert (d["daily_reps"], d["weekly_days"], d["reps_today"], d["streak"]) == (10, 7, 5, 1)
assert d["tasks"][1]["done"] and not d["tasks"][0]["done"] and d["suggestions"]

today = date(2026, 3, 10)
ago = lambda n: today - timedelta(days=n)
assert profile.streaks({ago(1), ago(2), ago(3)}, today) == (3, 3)      # today still open
assert profile.streaks({ago(0), ago(5), ago(6)}, today) == (1, 2)
assert profile.streaks({ago(2)}, today) == (0, 1)
assert profile.streaks(set(), today) == (0, 0)

assert fails(profile.delete_profile, guest, WRONG_PIN, path)
profile.delete_profile(guest, TEST_PIN, path)
assert not profile.has_profile("Test Student", path)

for _ in range(profile.MAX_TRIES):       # repeated wrong PINs lock the name for a while
    fails(profile.login, "Nobody", WRONG_PIN, path)
try:
    profile.login("Nobody", WRONG_PIN, path)
except profile.ProfileError as e:
    assert "Too many" in str(e)
print("profile tests passed")

# the week strip: Monday to Sunday of this week, a day is done when it had a workout
from datetime import date, timedelta
from backend.database import insights
_h = [{"created_at": (date(2026, 1, 8) - timedelta(days=n)).isoformat() + "T08:00:00", "reps": 5, "exercise": "squat", "form": "Good", "issues": {}}
      for n in (0, 2)]   # Thursday 8 Jan and Tuesday 6 Jan
_w = insights(_h, 30, 3, today=date(2026, 1, 8))["week"]
assert [x["day"] for x in _w] == list("MTWTFSS") and _w[3]["today"], _w
assert [x["done"] for x in _w] == [False, True, False, True, False, False, False], _w
assert [x["future"] for x in _w] == [False, False, False, False, True, True, True], _w
print("week strip test passed")