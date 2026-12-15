"""Chatbot tests. The API is never really called: urlopen is replaced."""
import io, json, os, sys, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend import coach as chat, coach as llm                      # noqa: E402

def ask(text, **kw):
    return chat.reply([{"role": "user", "content": text}], **kw)

os.environ.pop("LLM_API_KEY", None)
os.environ["LLM_MODEL"] = llm.DEFAULT_MODEL
r = ask("How do I do a squat?")
assert r["source"] == "offline" and r["reason"] == "no_key" and r["text"].startswith("Squat"), r
assert "doctor" in ask("mery ghutny me dard hai squat krty hue")["text"]
assert "streak is 2" in ask("my progress?", dashboard={"streak": 2, "reps_today": 5, "daily_reps": 30,
                                                      "total_reps": 40, "suggestions": [], "name": "x"})["text"]
for bad in ([], [{"role": "system", "content": "hi"}], [{"role": "assistant", "content": "hi"}]):
    try:
        chat.reply(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
assert len(chat.clean([{"role": "user", "content": "x" * 999}] * 20)) == chat.KEEP_MESSAGES

os.environ["LLM_API_KEY"] = "test-not-a-real-key"
sent = {}
def fake(req, timeout):
    sent.update(json.loads(req.data))
    return io.BytesIO(json.dumps({"choices": [{"message": {"content": "Sit back."}}]}).encode())
urllib.request.urlopen = fake
r = ask("squat?", dashboard={"name": "SecretName", "streak": 1, "total_reps": 3})
assert r == {"text": "Sit back.", "source": "llm", "reason": ""}, r
assert sent["model"] == "openai/gpt-oss-120b" and sent["reasoning_effort"] == "low"
assert "SecretName" not in json.dumps(sent)

def limited(req, timeout):
    raise urllib.error.HTTPError(req.full_url, 429, "limit", {}, None)
urllib.request.urlopen = limited
r = ask("push up tips")
assert r["source"] == "offline" and r["reason"] == "limit", r
print("all chat tests passed")
