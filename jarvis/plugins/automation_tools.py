"""Tools for the recurring automations in jarvis/routines.py: daily lines, price alerts and the repo update watch."""
from .. import routines


def add_routine(at="08:00", text="", kind="say", **_):
    if kind == "brief":
        text = text or "今日早报"
    if not text:
        return {"ok": False, "error": "give the text to say"}
    return routines.add_routine(at, text, kind)


def list_routines(**_):
    return routines.list_routines()


def remove_routine(id=None, **_):
    return routines.remove_routine(id)


def add_price_alert(symbol="", name="", above=None, below=None, **_):
    return routines.add_alert(symbol, name, above, below)


def list_price_alerts(**_):
    return routines.list_alerts()


def remove_price_alert(id=None, **_):
    return routines.remove_alert(id)


def repo_watch(action="status", hours=1, repo="shitoudaidi/GDDXX-Jarvis", **_):
    a = (action or "status").strip().lower()
    if a == "enable":
        return routines.set_watch(repo, hours, True)
    if a == "disable":
        return routines.set_watch(repo, hours, False)
    return routines.watch_status()


TOOLS = [
    {"type": "function", "function": {
        "name": "daily_routine",
        "description": "Recurring daily automation. action=add needs at (HH:MM 24h) and text (what Jarvis should say), or "
                       "kind='brief' for the morning brief (weather + plan + hot topics); list / remove (id).",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["add", "list", "remove"]},
            "at": {"type": "string"}, "text": {"type": "string"},
            "kind": {"type": "string", "enum": ["say", "brief"]}, "id": {"type": "integer"}}, "required": ["action"]}}},
    {"type": "function", "function": {
        "name": "price_alert",
        "description": "Watch a stock or fund and speak when it crosses a price. symbol: 6-digit stock code (600519) or "
                       "fund:161725; give above and/or below. action=add / list / remove.",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["add", "list", "remove"]},
            "symbol": {"type": "string"}, "name": {"type": "string"},
            "above": {"type": "number"}, "below": {"type": "number"}, "id": {"type": "integer"}}, "required": ["action"]}}},
    {"type": "function", "function": {
        "name": "repo_watch",
        "description": "Check the Jarvis source repository (github.com/shitoudaidi/GDDXX-Jarvis) for new commits now and then, "
                       "and speak a notice when an update appears. action=status / enable / disable; hours = check interval.",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["status", "enable", "disable"]},
            "hours": {"type": "number"}, "repo": {"type": "string"}}}}},
]
FNS = {"daily_routine": add_routine, "price_alert": add_price_alert, "repo_watch": repo_watch,
       "daily_routine_list": list_routines, "daily_routine_remove": remove_routine,
       "price_alert_list": list_price_alerts, "price_alert_remove": remove_price_alert}
DISPATCH = {"daily_routine": None, "price_alert": None, "repo_watch": repo_watch}
HINT = " For 定时播报 use daily_routine; 价格提醒 use price_alert; Jarvis 仓库更新检查 use repo_watch."


def _router(name):
    if name == "daily_routine":
        return lambda **kw: add_routine(**kw) if (kw.get("action") in (None, "add")) else (list_routines() if kw.get("action") == "list" else remove_routine(kw.get("id")))
    if name == "price_alert":
        return lambda **kw: add_price_alert(**kw) if (kw.get("action") in (None, "add")) else (list_price_alerts() if kw.get("action") == "list" else remove_price_alert(kw.get("id")))
    return repo_watch


def provide():
    return [(t, _router(t["function"]["name"])) for t in TOOLS], HINT
