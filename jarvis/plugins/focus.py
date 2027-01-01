"""专注计时 (focus timer): Jarvis stays quiet for N minutes, then tells you the time is up."""
import json
import time

from ..paths import DATA

FOCUS = DATA / "focus.json"


def _load():
    try:
        return json.loads(FOCUS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def focus_timer(action="status", minutes=25):
    a = (action or "status").strip().lower()
    cur = _load()
    if a == "start":
        m = max(1, int(minutes or 25))
        until = time.time() + m * 60
        DATA.mkdir(parents=True, exist_ok=True)
        FOCUS.write_text(json.dumps({"start": time.time(), "until": until, "minutes": m}), encoding="utf-8")
        return {"ok": True, "active": True, "minutes": m, "until": time.strftime("%H:%M", time.localtime(until))}
    if a in ("stop", "cancel"):
        try:
            FOCUS.unlink()
        except Exception:
            pass
        return {"ok": True, "active": False, "stopped": True}
    if cur.get("until") and cur["until"] > time.time():
        return {"ok": True, "active": True, "left_min": max(0, round((cur["until"] - time.time()) / 60))}
    return {"ok": True, "active": False}


TOOLS = [
    {"type": "function", "function": {
        "name": "focus_timer",
        "description": "专注计时/番茄钟: action=start (minutes, default 25) makes Jarvis stay quiet until the time is up, "
                       "then it reminds you; action=stop cancels; action=status tells the time left.",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["start", "stop", "status"]},
            "minutes": {"type": "integer"}}}}},
]
FNS = {"focus_timer": focus_timer}
HINT = " 专注计时/番茄钟 use focus_timer."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
