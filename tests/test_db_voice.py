import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend import database as db, coach as voice

SUMMARY = {"exercise": "squat", "reps": 8, "form": "Needs Improvement", "issues": {"shallow_squat": 6}}


def fresh():
    return os.path.join(tempfile.mkdtemp(), "t.db")


def test_user_created_once_case_insensitive():
    p = fresh()
    a = db.get_or_create_user("Ayesha", p)
    assert db.get_or_create_user("ayesha", p) == a
    assert db.get_or_create_user("  ", p) != a  # blank name becomes "Guest", a different user


def test_save_and_read_back():
    p = fresh(); u = db.get_or_create_user("Ayesha", p)
    db.save_session(u, SUMMARY, "Go deeper.", "rules", 42.5, p)
    db.save_session(u, {**SUMMARY, "reps": 12, "form": "Good", "issues": {}}, "Great!", "llm", 50, p)
    h = db.get_history(u, p)
    assert [s["reps"] for s in h] == [12, 8]            # newest first
    assert h[1]["issues"] == {"shallow_squat": 6} and h[1]["duration_s"] == 42.5
    st = db.get_stats(u, p)
    assert st["sessions"] == 2 and st["total_reps"] == 20 and st["good_form_sessions"] == 1
    assert st["reps_by_exercise"] == {"squat": 20}


def test_users_are_separate_and_delete_works():
    p = fresh(); a = db.get_or_create_user("A", p); b = db.get_or_create_user("B", p)
    db.save_session(a, SUMMARY, "", "rules", 1, p); db.save_session(b, SUMMARY, "", "rules", 1, p)
    db.delete_user_data(a, p)
    assert db.get_history(a, p) == [] and len(db.get_history(b, p)) == 1


def test_sql_injection_name_is_just_text():
    p = fresh(); u = db.get_or_create_user("x'); DROP TABLE sessions;--", p)
    db.save_session(u, SUMMARY, "", "rules", 1, p)
    assert len(db.get_history(u, p)) == 1


def test_voice_empty_text_and_failure_return_none(monkeypatch=None):
    assert voice.speak("") is None
    original = voice._synthesize
    voice._synthesize = lambda text, lang: (_ for _ in ()).throw(ConnectionError("offline"))
    try:
        assert voice.speak("hello") is None
    finally:
        voice._synthesize = original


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
