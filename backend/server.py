"""FastAPI backend for the React frontend. All the AI lives in ai/ (shared with Streamlit).

Run:  python -m uvicorn api.server:app --host 127.0.0.1 --port 8000
If frontend/dist exists (npm run build) the React page is served from the same address.
"""
from __future__ import annotations
import asyncio
import base64
import json
import os
import sys
import tempfile
import threading
import uuid
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2
import numpy as np
from fastapi import Body, FastAPI, File, Form, Header, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from ai.analyzer import AUTO, FrameAnalyzer
from ai.classifier import weights_available
from backend import database as profile
from backend.coach import get_feedback, reply as chat_reply, speak, suggestions
from backend.database import delete_user_data, get_history, get_or_create_user, get_stats, save_session
from ai.rep_counter import EXERCISES
from ai.video import analyze_video

MAX_UPLOAD = 200 * 1024 * 1024
VIDEO_EXT = (".mp4", ".mov", ".avi", ".mkv", ".webm")
LOCAL_HOSTS = {"localhost", "127.0.0.1"}

app = FastAPI(title="AI Fitness Coach API")
jobs: dict[str, dict] = {}        # uploaded-video analyses, kept in memory


def check_exercise(exercise: str) -> str:
    if exercise == AUTO and weights_available():
        return exercise
    if exercise in EXERCISES:
        return exercise
    raise ValueError("Unknown exercise")


def jpeg_b64(frame) -> str:
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
    return base64.b64encode(buf.tobytes()).decode() if ok else ""


def identity(name: str, token: str) -> int:
    """Whose history is this? A logged-in profile, or a guest name that has no profile."""
    if token:
        user = profile.user_from_token(token)
        if not user:
            raise HTTPException(401, "Please log in again.")
        return user["id"]
    if profile.has_profile(name):
        raise HTTPException(403, "This name has a profile. Log in to use it, or type another name.")
    return get_or_create_user(name)


def bearer(authorization: str) -> str:
    return authorization[7:] if authorization.startswith("Bearer ") else ""


def finish_session(summary: dict, duration_s: float, user: str, use_llm: bool, voice: bool, token: str = "",
                   reps: list | None = None) -> dict:
    """Feedback + suggestions + voice + save. Sessions with no complete rep are not saved."""
    reps = reps or []
    try:   # the last saved workout of the same exercise, to compare with
        earlier = get_history(identity(user, token))
        previous = next((s["reps"] for s in earlier if s["exercise"] == summary["exercise"]), None)
    except HTTPException:
        previous = None
    tips, tips_source = suggestions(summary, reps, previous, use_llm=use_llm)
    text, source = get_feedback(summary, use_llm=use_llm)
    audio = speak(text) if voice else None
    saved, note = summary["reps"] > 0, ""
    if saved:
        try:
            save_session(identity(user, token), summary, text, source, duration_s)
        except HTTPException as e:
            saved, note = False, f"Not saved. {e.detail}"
    return {"summary": summary, "feedback": text, "source": source, "saved": saved, "note": note,
            "duration_s": round(duration_s, 1), "reps": reps, "suggestions": tips, "suggestions_source": tips_source,
            "audio": base64.b64encode(audio).decode() if audio else None}


def finish_all(a: FrameAnalyzer, user: str, use_llm: bool, voice: bool, token: str = "") -> dict:
    """Result of a set. If the user changed exercise during it, every exercise gets its own result
    (`parts`), and the one with the most reps is the main one."""
    segs = a.segments()
    if len(segs) <= 1:
        return finish_session(a.summary(), a.duration_s, user, use_llm, voice, token, a.report())
    main = max(range(len(segs)), key=lambda i: segs[i]["summary"]["reps"])
    parts = [finish_session(g["summary"], g["duration_s"], user, use_llm, voice and i == main, token, g["report"])
             for i, g in enumerate(segs)]
    return {**parts[main], "parts": parts, "main": main}


@app.get("/api/config")
def config():
    return {"auto": weights_available(), "llm": bool(os.getenv("LLM_API_KEY")), "exercises": list(EXERCISES)}


# ------------------------------------------------------------------ uploaded video
def _run_job(job: dict, path: str, exercise: str, user: str, use_llm: bool, voice: bool, token: str, quick: bool = False):
    def on_frame(frame, info, i, total):
        job["progress"] = min((i + 1) / total, 1.0)
        job["live"] = {"reps": info["reps"], "exercise": info["exercise"]}
        job["frame"] = jpeg_b64(frame)

    try:
        a = analyze_video(path, exercise, 640, on_frame=on_frame, hud=False, stride=2 if quick else 1)
        job["result"] = finish_all(a, user, use_llm, voice, token)
    except Exception as e:  # report to the page instead of dying silently in a thread
        job["error"] = str(e) or e.__class__.__name__
    finally:
        job["done"] = True
        os.unlink(path)


@app.post("/api/analyze")
def analyze(file: UploadFile = File(...), exercise: str = Form("squat"), user: str = Form("Guest"),
            use_llm: bool = Form(False), voice: bool = Form(False), token: str = Form(""), quick: bool = Form(False)):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in VIDEO_EXT:
        raise HTTPException(400, "Please choose an MP4, MOV, AVI, MKV or WEBM video.")
    try:
        check_exercise(exercise)
    except ValueError as e:
        raise HTTPException(400, str(e))
    size = 0
    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD:
                break
            tmp.write(chunk)
    if size > MAX_UPLOAD:
        os.unlink(tmp.name)
        raise HTTPException(413, "Video is larger than 200 MB.")
    for old in [k for k, v in jobs.items() if v["done"]]:
        del jobs[old]
    job_id = uuid.uuid4().hex
    jobs[job_id] = {"progress": 0.0, "frame": None, "live": None, "done": False, "result": None, "error": None}
    threading.Thread(target=_run_job, args=(jobs[job_id], tmp.name, exercise, user, use_llm, voice, token, quick),
                     daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "Unknown job")
    return jobs[job_id]


# ------------------------------------------------------------------ history
@app.get("/api/history")
def history(user: str = "Guest", authorization: str = Header("")):
    uid = identity(user, bearer(authorization))
    return {"stats": get_stats(uid), "sessions": get_history(uid)}


@app.delete("/api/history")
def clear_history(user: str, authorization: str = Header("")):
    delete_user_data(identity(user, bearer(authorization)))
    return {"ok": True}


# ------------------------------------------------------------------ optional profile
def current_user(authorization: str) -> dict:
    user = profile.user_from_token(bearer(authorization))
    if not user:
        raise HTTPException(401, "Please log in again.")
    return user


def profile_call(fn, *args):
    try:
        return fn(*args)
    except profile.ProfileError as e:
        raise HTTPException(400, str(e))


@app.post("/api/profile/create")
def profile_create(name: str = Body(...), pin: str = Body(...)):
    return profile_call(profile.create_profile, name, pin)


@app.post("/api/profile/login")
def profile_login(name: str = Body(...), pin: str = Body(...)):
    return profile_call(profile.login, name, pin)


@app.post("/api/profile/logout")
def profile_logout(authorization: str = Header("")):
    profile.logout(bearer(authorization))
    return {"ok": True}


@app.get("/api/profile")
def profile_dashboard(authorization: str = Header("")):
    return profile.dashboard(current_user(authorization))


@app.put("/api/profile/goals")
def profile_goals(daily_reps: int = Body(...), weekly_days: int = Body(...), authorization: str = Header("")):
    profile.set_goals(current_user(authorization)["id"], daily_reps, weekly_days)
    return profile.dashboard(current_user(authorization))


@app.delete("/api/profile")
def profile_delete(pin: str = Body(..., embed=True), authorization: str = Header("")):
    profile_call(profile.delete_profile, current_user(authorization)["id"], pin)
    return {"ok": True}


# ------------------------------------------------------------------ trainer chatbot
@app.post("/api/chat")
def chat(messages: list = Body(..., embed=True), authorization: str = Header("")):
    user = profile.user_from_token(bearer(authorization))   # guests can chat too, without history
    try:
        return chat_reply(messages, profile.dashboard(user) if user else None)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ live webcam
@app.websocket("/ws/live")
async def live(ws: WebSocket, exercise: str = "squat"):
    """Browser sends one JPEG (binary) and waits for the answer before sending the next one.
    Text messages: {"type": "exercise" | "reset" | "finish", ...}"""
    origin = ws.headers.get("origin")
    if origin and urlparse(origin).hostname not in LOCAL_HOSTS:
        await ws.close(code=1008)          # other websites must not talk to the local server
        return
    await ws.accept()
    analyzer = None
    try:
        analyzer = FrameAnalyzer(check_exercise(exercise), hud=False)
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes"):
                frame = cv2.imdecode(np.frombuffer(msg["bytes"], np.uint8), cv2.IMREAD_COLOR)
                if frame is None:
                    await ws.send_json({"type": "error", "message": "Bad frame"})
                    continue
                frame, info = await asyncio.to_thread(analyzer.process, frame)
                await ws.send_json({"type": "frame", "image": jpeg_b64(frame), "reps": info["reps"],
                                    "exercise": analyzer.exercise, "warning": info["warning"],
                                    "detecting": info["detecting"],
                                    "issues": analyzer.summary()["issues"]})
            elif msg.get("text"):
                data = json.loads(msg["text"])
                if data.get("type") == "exercise":
                    analyzer.set_exercise(check_exercise(data["value"]))
                elif data.get("type") == "reset":
                    analyzer.reset()
                elif data.get("type") == "finish":
                    analyzer.finish()
                    result = await asyncio.to_thread(
                        finish_all, analyzer, data.get("user", "Guest"),
                        bool(data.get("use_llm")), bool(data.get("voice", False)), data.get("token", ""))
                    if result["saved"] or any(x["saved"] for x in result.get("parts", [])):
                        analyzer.reset()   # next set starts from zero, so a set is never saved twice
                    await ws.send_json({"type": "summary", **result})
    except (WebSocketDisconnect, RuntimeError):
        pass
    except (ValueError, KeyError, FileNotFoundError) as e:
        await ws.send_json({"type": "error", "message": str(e)})
        await ws.close()
    finally:
        if analyzer:
            analyzer.detector.close()


DIST = os.path.join(ROOT, "frontend", "dist")
if os.path.isdir(DIST):
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
