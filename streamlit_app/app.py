"""AI Fitness Coach - Streamlit page.   Run:  streamlit run app/main.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2
import pandas as pd
import streamlit as st

from ai.analyzer import AUTO, FrameAnalyzer
from ai.classifier import weights_available
from backend.coach import get_feedback, speak
from backend.database import delete_user_data, get_history, get_or_create_user, get_stats, has_profile, save_session
from ai.rep_counter import EXERCISES
from ai.video import analyze_video

LABELS = {"squat": "Squat", "push_up": "Push-up", "biceps_curl": "Biceps curl"}
MAX_WIDTH = 640

st.set_page_config(page_title="AI Fitness Coach", page_icon="💪", layout="wide")
st.title("💪 AI Fitness Coach")
st.caption("Pose estimation (MediaPipe BlazePose) → joint angles → rep counting and form check → "
           "coaching feedback → voice → workout history")

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Settings")
    user_name = st.text_input("Your name", value="Guest", max_chars=40,
                              help="Your workout history is saved under this name on this computer.")
    auto_ok = weights_available()
    options = ([AUTO] if auto_ok else []) + list(EXERCISES)
    exercise = st.selectbox("Exercise", options, format_func={**LABELS, AUTO: "🤖 Auto-detect (BiLSTM)"}.get)
    if not auto_ok:
        st.caption("Auto-detect is off. Train the BiLSTM (training/Train_Exercise_BiLSTM.ipynb) and put "
                   "exercise_bilstm.npz into the models folder.")
    has_key = bool(os.getenv("LLM_API_KEY"))
    use_llm = st.toggle("LLM coaching feedback", value=has_key, disabled=not has_key)
    st.caption("LLM key found ✅" if has_key else "No LLM key set, using rule-based feedback. See .env.example")
    use_voice = st.toggle("Speak the feedback", value=False,
                          help="Uses Google text-to-speech (gTTS). Needs internet; only the feedback sentence is sent.")
    st.divider()
    st.caption("Tip: keep your whole body in view, from the side, with good light.")

if has_profile(user_name):
    st.warning("This name has a PIN-protected profile. Use the React app to log in, or type another name.")
    st.stop()
user_id = get_or_create_user(user_name)


def finish_session(summary: dict, duration_s: float) -> bool:
    """Show the summary, speak the feedback and save the workout. Returns True if saved."""
    c1, c2, c3 = st.columns(3)
    c1.metric("Exercise", LABELS.get(summary["exercise"], "Not detected"))
    c2.metric("Reps", summary["reps"])
    c3.metric("Form", summary["form"])
    if summary["issues"]:
        st.write("**Form issues found:**")
        for k, v in summary["issues"].items():
            st.write(f"- {k.replace('_', ' ')}: {v} rep(s)")
    text, source = get_feedback(summary, use_llm=use_llm)
    st.success(text)
    st.caption("Written by the LLM" if source == "llm" else "Rule-based feedback")
    if use_voice:
        audio = speak(text)
        if audio:
            st.audio(audio, format="audio/mp3", autoplay=True)
        else:
            st.caption("🔇 Voice unavailable right now (no internet?). Feedback is shown as text.")
    if summary["reps"] == 0:
        st.info("No complete reps were counted, so this session was not saved.")
        return False
    save_session(user_id, summary, text, source, duration_s)
    st.caption(f"✅ Saved to the history of {user_name.strip() or 'Guest'}.")
    return True


tab_video, tab_live, tab_hist = st.tabs(["📁 Upload a video", "📷 Live webcam", "📊 History"])

# ------------------------------------------------------------- upload video
with tab_video:
    up = st.file_uploader("Choose an exercise video", type=["mp4", "mov", "avi", "mkv"])
    if up and st.button("Analyze video", type="primary"):
        with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(up.name)[1]) as tmp:
            tmp.write(up.read())
            path = tmp.name
        frame_box, bar = st.empty(), st.progress(0.0)

        def show(frame, info, i, total):
            if i % 3 == 0:  # refresh the picture every 3rd frame to keep it fast
                frame_box.image(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), channels="RGB")
            bar.progress(min((i + 1) / total, 1.0))

        try:
            analyzer = analyze_video(path, exercise, MAX_WIDTH, on_frame=show)
        except ValueError as e:
            st.error(str(e))
            st.stop()
        finally:
            os.unlink(path)
        bar.empty()
        st.subheader("Session summary")
        finish_session(analyzer.summary(), analyzer.duration_s)

# ------------------------------------------------------------- live webcam
with tab_live:
    try:
        import av
        from streamlit_webrtc import webrtc_streamer, WebRtcMode

        class Processor:
            def __init__(self):
                self.analyzer = FrameAnalyzer(exercise)

            def recv(self, frame):
                img = frame.to_ndarray(format="bgr24")
                img, _ = self.analyzer.process(img)
                return av.VideoFrame.from_ndarray(img, format="bgr24")

        ctx = webrtc_streamer(
            key="live", mode=WebRtcMode.SENDRECV, video_processor_factory=Processor,
            media_stream_constraints={"video": {"width": 640, "height": 480}, "audio": False},
            async_processing=True)
        if ctx.video_processor:
            analyzer = ctx.video_processor.analyzer
            analyzer.set_exercise(exercise)
            c1, c2 = st.columns(2)
            if c1.button("Finish set & save", type="primary"):
                if finish_session(analyzer.summary(), analyzer.duration_s):
                    analyzer.reset()  # start the next set from zero, so a set is never saved twice
            if c2.button("Reset counter"):
                analyzer.reset()
        else:
            st.info("Press START, allow the camera, and start exercising.")
    except ImportError:
        st.error("streamlit-webrtc is not installed. Run: pip install -r requirements.txt")

# ------------------------------------------------------------------ history
with tab_hist:
    st.subheader(f"Workout history: {user_name.strip() or 'Guest'}")
    history = get_history(user_id)
    if not history:
        st.info("No saved workouts yet. Finish a session and it will appear here.")
    else:
        stats = get_stats(user_id)
        m1, m2, m3 = st.columns(3)
        m1.metric("Sessions", stats["sessions"])
        m2.metric("Total reps", stats["total_reps"])
        m3.metric("Good-form sessions", f'{stats["good_form_sessions"]} / {stats["sessions"]}')

        df = pd.DataFrame(history)
        df["created_at"] = pd.to_datetime(df["created_at"])
        df["Exercise"] = df["exercise"].map(LABELS)
        chart = df.pivot_table(index="created_at", columns="Exercise", values="reps", aggfunc="sum").sort_index()
        st.write("**Reps per session**")
        st.line_chart(chart, height=240)

        show = pd.DataFrame({
            "Date": df["created_at"].dt.strftime("%Y-%m-%d %H:%M"),
            "Exercise": df["Exercise"], "Reps": df["reps"], "Form": df["form"],
            "Duration (s)": df["duration_s"].round(0), "Feedback": df["feedback"]})
        st.dataframe(show, width="stretch", hide_index=True)

        with st.expander("Delete my history"):
            sure = st.checkbox("Yes, permanently delete all saved workouts for this name")
            if st.button("Delete", disabled=not sure):
                delete_user_data(user_id)
                st.rerun()
