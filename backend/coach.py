"""The coach: Groq / LLM client, the message after a workout, suggestions, the trainer chat and the voice."""
from __future__ import annotations
import io
import json
import os
import re
import urllib.error
import urllib.request
from ai.rep_counter import TIPS
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout


# ============================================================================
# llm.py -> One small client for an OpenAI-compatible chat API (Groq by default), used by feedback and chat.
# ============================================================================
try:  # optional: read .env if python-dotenv is installed
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DEFAULT_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"


def has_key() -> bool:
    return bool(os.getenv("LLM_API_KEY"))


def chat_completion(messages: list[dict], max_tokens: int, timeout: float = 12.0) -> tuple[str | None, str]:
    """Returns (text, "") on success, else (None, reason): no_key, bad_key, limit or unreachable."""
    key = os.getenv("LLM_API_KEY")
    if not key:
        return None, "no_key"
    model = os.getenv("LLM_MODEL") or DEFAULT_MODEL
    payload = {"model": model, "messages": messages, "temperature": 0.5, "max_tokens": max_tokens}
    if "gpt-oss" in model:            # it thinks before answering; keep that short to save tokens
        payload["reasoning_effort"] = "low"
    req = urllib.request.Request(os.getenv("LLM_API_URL") or DEFAULT_URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}",
                                          "User-Agent": "ai-fitness-coach/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = (json.load(r)["choices"][0]["message"]["content"] or "").strip()
        return (text, "") if text else (None, "unreachable")
    except urllib.error.HTTPError as e:
        return None, {401: "bad_key", 403: "bad_key", 429: "limit"}.get(e.code, "unreachable")
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, TypeError, ValueError):
        return None, "unreachable"


# ============================================================================
# feedback.py -> Coaching feedback: LLM API when available, rule-based text otherwise.
# ============================================================================
NAMES = {"squat": "squat", "push_up": "push-up", "biceps_curl": "biceps curl"}


def rule_based_feedback(summary: dict) -> str:
    ex = NAMES.get(summary["exercise"], summary["exercise"] or "exercise")
    reps = summary["reps"]
    if reps == 0:
        return f"I haven't counted any {ex} yet. Start moving when you are ready."
    issues = summary.get("issues", {})
    if not issues:
        return f"Great work! {reps} clean {ex}s with good form. Keep it up."
    main = max(issues, key=issues.get)
    tips = TIPS.get(main, "focus on controlled, full-range movement")
    return f"Good effort, {reps} {ex}s done. Next set, {tips}."


def _llm_prompt(summary: dict) -> list[dict]:
    system = ("You are a friendly, concise fitness coach speaking to someone mid-workout. "
              "Reply in at most two short sentences, encouraging, with at most one concrete tip. "
              "Use ONLY the facts given. Do not invent numbers or medical advice.")
    user = "Workout summary: " + json.dumps(summary)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def llm_feedback(summary: dict, timeout: float = 8.0) -> str | None:
    """Returns None on any problem, so the rule-based text is used instead."""
    # the limit leaves room for the model's hidden reasoning; the prompt keeps the reply short
    return chat_completion(_llm_prompt(summary), max_tokens=400, timeout=timeout)[0]

def get_feedback(summary: dict, use_llm: bool = True) -> tuple[str, str]:
    """Returns (text, source) where source is 'llm' or 'rules'."""
    if use_llm:
        text = llm_feedback(summary)
        if text:
            return text, "llm"
    return rule_based_feedback(summary), "rules"


# ============================================================================
# chat.py -> Trainer chatbot: asks the LLM, and falls back to prepared answers when it cannot.
# ============================================================================
KEEP_MESSAGES, MAX_CHARS = 6, 600

SYSTEM = (
    "You are Coach, a friendly personal trainer inside the AI Fitness Coach app. The app counts squats, "
    "push-ups and biceps curls from a webcam or an uploaded video and warns about form. "
    "Answer only about exercise, form, training plans, warm-up, recovery, general healthy eating and using "
    "this app; politely decline anything else. You are not a doctor: for pain, injury, dizziness, chest "
    "pain or a medical condition, tell the user to stop and see a doctor or a qualified trainer, and do not "
    "diagnose. Never invent workout numbers. Reply in the user's language (English, Urdu or Roman Urdu), "
    "in under 90 words, as plain text without markdown."
)

# offline answers: the first entry whose words appear in the question wins
OFFLINE = [
    (r"pain|hurt|injur|dizz|chest|dard|chot|chakkar",
     "Stop the exercise now. I can't diagnose pain or injuries, so please see a doctor or a qualified trainer "
     "before training that part again."),
    (r"squat",
     "Squat: feet shoulder-width, chest up, sit back and down until your thighs are close to parallel, keep "
     "your heels on the floor and knees following your toes. Start with 3 sets of 8 to 12."),
    (r"push[\s-]?up",
     "Push-up: hands a bit wider than your shoulders, body in one straight line, lower your chest close to the "
     "floor, then press up. Too hard? Do them on your knees or against a wall."),
    (r"curl|bicep",
     "Biceps curl: elbows close to your sides, lift without swinging your back, squeeze at the top and lower "
     "slowly. Pick a weight you can control for 10 to 12 reps."),
    (r"warm|stretch|rest|recover|sore|araam|thak",
     "Warm up for 5 minutes (march, arm circles, easy squats). Rest 30 to 90 seconds between sets and give a "
     "sore muscle a day or two before training it hard again."),
    (r"count|camera|detect|video|webcam|ginti|gin",
     "For good counting keep your whole body in the frame, stand side on, about 2 to 3 metres away, in good "
     "light, and move through the full range."),
    (r"diet|food|eat|protein|water|weight|khana|wazan",
     "Eat regular balanced meals with protein (eggs, daal, chicken, yogurt), vegetables and enough water. "
     "For a weight plan or a health condition, ask a doctor or dietitian."),
    (r"plan|begin|start|routine|week|shuru|schedule",
     "Beginner plan, 3 days a week: squats 3x10, push-ups 3x6 (knees are fine), biceps curls 3x10. Rest a day "
     "between, and add a rep or two each week."),
]
DEFAULT_ANSWER = ("I can help with squats, push-ups, biceps curls, warm-up, rest, a beginner plan and how to "
                  "get accurate counting. What would you like to know?")


def offline_answer(question: str, facts: dict | None = None) -> str:
    q = question.lower()
    if facts and re.search(r"progress|history|streak|today|suggest|mashwara|meri|my ", q):
        tips = " ".join(facts.get("suggestions", [])[:2])
        return (f"Your streak is {facts['streak']} day(s), {facts['reps_today']} of {facts['daily_reps']} reps "
                f"today, {facts['total_reps']} reps in total. {tips}").strip()
    for words, answer in OFFLINE:
        if re.search(words, q):
            return answer
    return DEFAULT_ANSWER


def clean(messages: list) -> list[dict]:
    """Keep only well-formed user/assistant turns, the last few, ending with the user's question."""
    good = [{"role": m["role"], "content": m["content"].strip()[:MAX_CHARS]} for m in messages
            if isinstance(m, dict) and m.get("role") in ("user", "assistant")
            and isinstance(m.get("content"), str) and m["content"].strip()]
    if not good or good[-1]["role"] != "user":
        raise ValueError("Type a question first.")
    return good[-KEEP_MESSAGES:]


def reply(messages: list, dashboard: dict | None = None) -> dict:
    """{"text", "source": "llm" | "offline", "reason"}"""
    turns = clean(messages)
    facts = None
    if dashboard:
        keys = ("streak", "reps_today", "daily_reps", "week_days", "weekly_days", "total_reps", "bests", "suggestions")
        facts = {k: dashboard[k] for k in keys if k in dashboard}
    system = SYSTEM
    if facts:
        system += " The user's workout numbers from the app: " + json.dumps(facts)
    text, reason = chat_completion([{"role": "system", "content": system}, *turns], max_tokens=600)
    if text:
        return {"text": text, "source": "llm", "reason": ""}
    return {"text": offline_answer(turns[-1]["content"], facts), "source": "offline", "reason": reason}


# ============================================================================
# advice.py -> Suggestions after a set: written by the LLM when a key works, otherwise by rules.
# ============================================================================
FAST_REP = 1.5   # seconds; a rep quicker than this is rushed


def _join(numbers: list[int]) -> str:
    text = [str(n) for n in numbers]
    return text[0] if len(text) == 1 else ", ".join(text[:-1]) + " and " + text[-1]


def rule_suggestions(summary: dict, reps: list[dict], previous: int | None = None) -> list[str]:
    name = NAMES.get(summary.get("exercise"), "exercise")
    if not summary.get("reps"):
        return ["No complete rep was counted. Keep your whole body in the picture, side on, in good light.",
                "Move through the full range: all the way down and all the way back up."]
    out = []
    bad = [r for r in reps if r["issues"]]
    for issue in summary.get("issues", {}):
        numbers = [r["n"] for r in bad if issue in r["issues"]]
        if numbers:
            out.append(f"Rep {_join(numbers)}: {TIPS.get(issue, 'control the whole movement')}.")
    times = [r["seconds"] for r in reps if r["seconds"]]
    if times and sum(times) / len(times) < FAST_REP:
        out.append(f"You are rushing ({sum(times) / len(times):.1f} s per rep). Take about 2 to 3 seconds each.")
    late = [r for r in bad if r["n"] > len(reps) / 2]
    if len(bad) >= 2 and len(late) == len(bad):
        out.append("Your form dropped in the later reps, which points to tiredness. Rest a little longer.")
    if previous is not None and previous != summary["reps"]:
        out.append(f"Last time you did {previous} {name} reps, today {summary['reps']}."
                   + (" Good progress." if summary["reps"] > previous else " Quality matters more than the number."))
    out.append(f"All reps were clean. Next time try {summary['reps'] + 2} {name} reps." if not bad else
               f"Next set, repeat {summary['reps']} {name} reps and make every one full.")
    return out[:4]


def suggestions(summary: dict, reps: list[dict], previous: int | None = None,
                use_llm: bool = True) -> tuple[list[str], str]:
    """Returns (lines, source) where source is 'llm' or 'rules'."""
    if use_llm and summary.get("reps"):
        data = {"exercise": summary["exercise"], "reps": summary["reps"], "previous_reps": previous,
                "per_rep": [{"n": r["n"], "seconds": r["seconds"], "lowest_joint_angle": r["angle"],
                             "problems": r["issues"]} for r in reps[:30]]}
        system = ("You are a concise fitness coach. From the data give exactly 3 practical suggestions for the "
                  "next set, one per line, at most 18 words each, plain text, no numbering or markdown. "
                  "Use only the facts given. No medical advice.")
        text, _ = chat_completion([{"role": "system", "content": system},
                                   {"role": "user", "content": json.dumps(data)}], max_tokens=600)
        lines = [line.strip(" -•*\t") for line in (text or "").splitlines()]
        lines = [line for line in lines if line]
        if lines:
            return lines[:4], "llm"
    return rule_suggestions(summary, reps, previous), "rules"


# ============================================================================
# voice.py -> Text-to-speech with gTTS. Needs internet; fails softly (returns None) when offline.
# ============================================================================
def _synthesize(text: str, lang: str) -> bytes:
    from gtts import gTTS
    buf = io.BytesIO()
    gTTS(text=text, lang=lang).write_to_fp(buf)
    return buf.getvalue()


def speak(text: str, lang: str = "en", timeout: float = 8.0) -> bytes | None:
    """Returns MP3 bytes, or None if speech could not be produced (offline, blocked, empty text)."""
    text = (text or "").strip()
    if not text:
        return None
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        return pool.submit(_synthesize, text, lang).result(timeout=timeout) or None
    except (FutureTimeout, Exception):
        return None
    finally:
        pool.shutdown(wait=False)
