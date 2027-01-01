"""每日确认 (daily confirmation): Jarvis asks you a few things each morning and remembers the answers."""
import json
import time

from ..paths import DATA

CONFIRM = DATA / "confirm.json"


def _load():
    try:
        return json.loads(CONFIRM.read_text(encoding="utf-8"))
    except Exception:
        return {"items": [], "asked": ""}


def _save(d):
    DATA.mkdir(parents=True, exist_ok=True)
    CONFIRM.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def daily_confirm(action="list", text=""):
    """Add, list, resolve or clear the few things Jarvis checks with you each morning."""
    a = (action or "list").strip().lower()
    d = _load()
    if a == "add" and text.strip():
        d["items"].append({"text": text.strip(), "at": time.strftime("%Y-%m-%d %H:%M")})
        _save(d)
        return {"ok": True, "count": len(d["items"])}
    if a == "resolve":
        t = text.strip()
        d["items"] = [i for i in d["items"] if t not in i.get("text", "")]
        _save(d)
        return {"ok": True, "count": len(d["items"])}
    if a in ("clear", "done"):
        d["items"] = []
        _save(d)
        return {"ok": True, "count": 0}
    return {"ok": True, "items": d.get("items", [])}


TOOLS = [
    {"type": "function", "function": {
        "name": "daily_confirm",
        "description": "每天早上要跟用户确认的事项：action=list 列出, add (text) 加一条, resolve (text) 标记已确认, clear 清空。",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["list", "add", "resolve", "clear"]},
            "text": {"type": "string"}}, "required": ["action"]}}},
]
FNS = {"daily_confirm": daily_confirm}
HINT = " 每日确认清单 use daily_confirm."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
