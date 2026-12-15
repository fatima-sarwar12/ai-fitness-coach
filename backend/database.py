"""Everything stored in SQLite: workouts, profiles, PIN login, goals, streak and the dashboard numbers."""
from __future__ import annotations
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timedelta
from datetime import datetime


# ============================================================================
# db.py -> SQLite storage: users and workout sessions (the 'history' of the AI Fitness Coach).
# ============================================================================
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.getenv("FITNESS_DB") or os.path.join(ROOT, "data", "fitness.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    exercise TEXT NOT NULL,
    reps INTEGER NOT NULL,
    form TEXT NOT NULL,
    issues TEXT NOT NULL,
    feedback TEXT,
    feedback_source TEXT,
    duration_s REAL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, created_at);
"""


def _connect(path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db(path: str = DEFAULT_DB) -> None:
    with closing(_connect(path)) as con, con:
        con.executescript(SCHEMA)


def get_or_create_user(name: str, path: str = DEFAULT_DB) -> int:
    name = (name or "").strip() or "Guest"
    init_db(path)
    with closing(_connect(path)) as con, con:
        row = con.execute("SELECT id FROM users WHERE name = ? COLLATE NOCASE", (name,)).fetchone()
        if row:
            return row["id"]
        cur = con.execute("INSERT INTO users (name, created_at) VALUES (?, ?)",
                          (name, datetime.now().isoformat(timespec="seconds")))
        return cur.lastrowid


def save_session(user_id: int, summary: dict, feedback: str = "", feedback_source: str = "",
                 duration_s: float | None = None, path: str = DEFAULT_DB) -> int:
    """Stores one workout. `summary` is RepCounter.summary()."""
    init_db(path)
    with closing(_connect(path)) as con, con:
        cur = con.execute(
            "INSERT INTO sessions (user_id, exercise, reps, form, issues, feedback, feedback_source,"
            " duration_s, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, summary["exercise"], int(summary["reps"]), summary["form"],
             json.dumps(summary.get("issues", {})), feedback, feedback_source, duration_s,
             datetime.now().isoformat(timespec="seconds")))
        return cur.lastrowid


def get_history(user_id: int, path: str = DEFAULT_DB) -> list[dict]:
    """Sessions of one user, newest first."""
    init_db(path)
    with closing(_connect(path)) as con:
        rows = con.execute("SELECT * FROM sessions WHERE user_id = ? ORDER BY created_at DESC, id DESC",
                           (user_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["issues"] = json.loads(d["issues"] or "{}")
        out.append(d)
    return out


def get_stats(user_id: int, path: str = DEFAULT_DB) -> dict:
    h = get_history(user_id, path)
    by_ex: dict[str, int] = {}
    for s in h:
        by_ex[s["exercise"]] = by_ex.get(s["exercise"], 0) + s["reps"]
    return {"sessions": len(h), "total_reps": sum(s["reps"] for s in h), "reps_by_exercise": by_ex,
            "good_form_sessions": sum(1 for s in h if s["form"] == "Good")}


def delete_user_data(user_id: int, path: str = DEFAULT_DB) -> None:
    """Lets a user erase their own history."""
    with closing(_connect(path)) as con, con:
        con.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


# ============================================================================
# profile.py -> Optional user profiles: name + PIN, login tokens, goals, streaks, daily tasks and suggestions.
# ============================================================================
MIN_PIN, MAX_TRIES, LOCK_SECONDS = 4, 5, 60
NAMES = {"squat": "squats", "push_up": "push-ups", "biceps_curl": "biceps curls"}
ADVICE = {
    "shallow_squat": "Your squats are often shallow. Sit back until your thighs are close to parallel.",
    "shallow_pushup": "Lower your chest further on push-ups.",
    "incomplete_curl": "Finish each curl: bring the weight all the way up.",
    "hips_not_aligned": "Keep shoulders, hips and ankles in one line during push-ups.",
    "half_rep": "Some reps stopped halfway. Finish each one: all the way down and all the way up.",
}
_failed: dict[str, list] = {}     # name -> [wrong tries, locked until]


class ProfileError(Exception):
    pass


def init_profiles(path: str = DEFAULT_DB) -> None:
    init_db(path)
    with closing(_connect(path)) as con, con:
        have = {r["name"] for r in con.execute("PRAGMA table_info(users)")}
        for column, kind in (("pin_hash", "TEXT"), ("salt", "TEXT"),
                             ("daily_reps", "INTEGER DEFAULT 30"), ("weekly_days", "INTEGER DEFAULT 3")):
            if column not in have:
                con.execute(f"ALTER TABLE users ADD COLUMN {column} {kind}")
        con.execute("CREATE TABLE IF NOT EXISTS tokens (token_hash TEXT PRIMARY KEY,"
                    " user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL)")


def _hash_pin(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 200_000).hex()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _find(con, name: str):
    return con.execute("SELECT * FROM users WHERE name = ? COLLATE NOCASE", (name.strip(),)).fetchone()


def _new_token(con, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    con.execute("INSERT INTO tokens VALUES (?, ?, ?)",
                (_hash_token(token), user_id, datetime.now().isoformat(timespec="seconds")))
    return token


def has_profile(name: str, path: str = DEFAULT_DB) -> bool:
    init_profiles(path)
    with closing(_connect(path)) as con:
        row = _find(con, name or "Guest")
        return bool(row and row["pin_hash"])


def create_profile(name: str, pin: str, path: str = DEFAULT_DB) -> dict:
    name, pin = (name or "").strip(), (pin or "").strip()
    if not 2 <= len(name) <= 40 or name.lower() == "guest":
        raise ProfileError("Choose a name of 2 to 40 characters (not “Guest”).")
    if not (pin.isdigit() and MIN_PIN <= len(pin) <= 8):
        raise ProfileError("The PIN must be 4 to 8 digits.")
    init_profiles(path)
    salt = secrets.token_hex(16)
    with closing(_connect(path)) as con, con:
        row = _find(con, name)
        if row and row["pin_hash"]:
            raise ProfileError("This name already has a profile. Log in instead.")
        if row:   # earlier guest workouts under this name move into the profile
            uid = row["id"]
        else:
            uid = con.execute("INSERT INTO users (name, created_at) VALUES (?, ?)",
                              (name, datetime.now().isoformat(timespec="seconds"))).lastrowid
        con.execute("UPDATE users SET pin_hash = ?, salt = ? WHERE id = ?", (_hash_pin(pin, salt), salt, uid))
        moved = con.execute("SELECT COUNT(*) AS n FROM sessions WHERE user_id = ?", (uid,)).fetchone()["n"]
        token = _new_token(con, uid)
        saved_name = _find(con, name)["name"]
    return {"token": token, "name": saved_name, "moved": moved}


def login(name: str, pin: str, path: str = DEFAULT_DB) -> dict:
    key = (name or "").strip().lower()
    tries, until = _failed.get(key, [0, 0])
    if time.time() < until:
        raise ProfileError("Too many wrong tries. Wait a minute and try again.")
    init_profiles(path)
    with closing(_connect(path)) as con, con:
        row = _find(con, key)
        if not row or not row["pin_hash"] or not hmac.compare_digest(row["pin_hash"], _hash_pin(pin.strip(), row["salt"])):
            tries += 1
            _failed[key] = [0, time.time() + LOCK_SECONDS] if tries >= MAX_TRIES else [tries, 0]
            raise ProfileError("Wrong name or PIN.")
        _failed.pop(key, None)
        return {"token": _new_token(con, row["id"]), "name": row["name"], "moved": 0}


def user_from_token(token: str, path: str = DEFAULT_DB) -> dict | None:
    if not token:
        return None
    init_profiles(path)
    with closing(_connect(path)) as con:
        row = con.execute("SELECT u.* FROM tokens t JOIN users u ON u.id = t.user_id WHERE t.token_hash = ?",
                          (_hash_token(token),)).fetchone()
    return dict(row) if row else None


def logout(token: str, path: str = DEFAULT_DB) -> None:
    init_profiles(path)
    with closing(_connect(path)) as con, con:
        con.execute("DELETE FROM tokens WHERE token_hash = ?", (_hash_token(token),))


def set_goals(user_id: int, daily_reps: int, weekly_days: int, path: str = DEFAULT_DB) -> None:
    with closing(_connect(path)) as con, con:
        con.execute("UPDATE users SET daily_reps = ?, weekly_days = ? WHERE id = ?",
                    (min(500, max(1, int(daily_reps))), min(7, max(1, int(weekly_days))), user_id))


def delete_profile(user_id: int, pin: str, path: str = DEFAULT_DB) -> None:
    with closing(_connect(path)) as con, con:
        row = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row or not hmac.compare_digest(row["pin_hash"] or "", _hash_pin(pin.strip(), row["salt"])):
            raise ProfileError("Wrong PIN.")
        for table, column in (("sessions", "user_id"), ("tokens", "user_id"), ("users", "id")):
            con.execute(f"DELETE FROM {table} WHERE {column} = ?", (user_id,))


# ------------------------------------------------------------------ what the dashboard shows
def streaks(days: set[date], today: date) -> tuple[int, int]:
    """(current, best) number of days in a row with a workout. Today not done yet keeps the streak."""
    day = today if today in days else today - timedelta(days=1)
    current = 0
    while day in days:
        current, day = current + 1, day - timedelta(days=1)
    best = run = 0
    previous = None
    for d in sorted(days):
        run = run + 1 if previous and d - previous == timedelta(days=1) else 1
        best, previous = max(best, run), d
    return current, best


def insights(history: list[dict], daily_reps: int, weekly_days: int, today: date | None = None) -> dict:
    today = today or date.today()
    day_of = lambda s: datetime.fromisoformat(s["created_at"]).date()
    days = {day_of(s) for s in history}
    todays = [s for s in history if day_of(s) == today]
    reps_today = sum(s["reps"] for s in todays)
    week_days = len({d for d in days if (today - d).days < 7})
    totals = {e: sum(s["reps"] for s in history if s["exercise"] == e) for e in NAMES}
    bests = {e: max((s["reps"] for s in history if s["exercise"] == e), default=0) for e in NAMES}
    weakest = min(NAMES, key=lambda e: totals[e])
    current, best = streaks(days, today)
    # this calendar week, Monday to Sunday, for the week strip: which days had a workout
    monday = today - timedelta(days=today.weekday())
    week = [{"date": (monday + timedelta(days=i)).isoformat(), "day": "MTWTFSS"[i],
             "done": (monday + timedelta(days=i)) in days, "today": monday + timedelta(days=i) == today,
             "future": monday + timedelta(days=i) > today} for i in range(7)]

    tasks = [
        {"text": f"Do {daily_reps} reps today", "done": reps_today >= daily_reps,
         "progress": f"{min(reps_today, daily_reps)} / {daily_reps}"},
        {"text": "Finish one set with good form", "done": any(s["form"] == "Good" for s in todays), "progress": ""},
        {"text": f"Include some {NAMES[weakest]}", "done": any(s["exercise"] == weakest for s in todays), "progress": ""},
    ]

    tips = []
    if not history:
        tips.append("Do your first workout to start your streak.")
    else:
        issues: dict[str, int] = {}
        for s in history[:10]:
            for k, v in s["issues"].items():
                issues[k] = issues.get(k, 0) + v
        if issues:
            tips.append(ADVICE.get(max(issues, key=issues.get), "Watch your form."))
        idle = (today - max(days)).days
        if idle >= 2:
            tips.append(f"It has been {idle} days since your last workout. A short set today gets you going again.")
        elif current >= 3:
            tips.append(f"{current} days in a row. Great consistency, keep one rest day in your week too.")
        tips.append(f"You have done the fewest {NAMES[weakest]}. Add a set for balance.")

    return {"streak": current, "best_streak": best, "reps_today": reps_today, "week_days": week_days,
            "daily_reps": daily_reps, "weekly_days": weekly_days, "workouts": len(history),
            "total_reps": sum(totals.values()), "bests": bests, "tasks": tasks, "focus": weakest, "week": week, "suggestions": tips}


def dashboard(user: dict, path: str = DEFAULT_DB) -> dict:
    return {"name": user["name"], **insights(get_history(user["id"], path), user["daily_reps"] or 30,
                                             user["weekly_days"] or 3)}
