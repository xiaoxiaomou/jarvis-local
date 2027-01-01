"""Recurring automations driven by the voice service tick (~every 60 s while a HUD window is connected).

  ~/.jarvis/routines.json    daily lines: [{"id", "at": "HH:MM", "text": "...", "kind": "say"|"brief"}]
  ~/.jarvis/alerts.json      price alerts: [{"id", "symbol", "above", "below"}]
  ~/.jarvis/repo_watch.json  Jarvis repo update watch: {"repo", "last": "<sha>", "checked": <epoch>, "hours": 1}

Everything is announced through service.speak_alone(), so it never interrupts a conversation.
"""
import json
import os
import time
import urllib.request

from .paths import DATA

ROUTINES = DATA / "routines.json"
ALERTS = DATA / "alerts.json"
STATE = DATA / "routines_state.json"
WATCH = DATA / "repo_watch.json"
FOCUS = DATA / "focus.json"
UA = {"User-Agent": "Jarvis/2.0.4 (+routines)"}


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save(path, data):
    DATA.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _today():
    return time.strftime("%Y-%m-%d")


# -- daily routines -----------------------------------------------------------
def add_routine(at, text, kind="say"):
    rs = _load(ROUTINES, [])
    at = (at or "08:00").strip()
    if len(at) == 4 and at[1] == ":":
        at = "0" + at
    rid = max([r.get("id", 0) for r in rs] + [0]) + 1
    rs.append({"id": rid, "at": at, "text": (text or "").strip(), "kind": kind if kind in ("say", "brief") else "say"})
    _save(ROUTINES, rs)
    return {"ok": True, "routine": rs[-1]}


def list_routines():
    return {"ok": True, "routines": _load(ROUTINES, [])}


def remove_routine(rid=None):
    rs = _load(ROUTINES, [])
    left = [r for r in rs if r.get("id") != rid]
    if len(left) == len(rs):
        return {"ok": False, "error": f"no routine {rid}"}
    _save(ROUTINES, left)
    return {"ok": True, "routines": left}


def _brief_text():
    """Morning brief: weather now + today's plan + hot topics."""
    parts = []
    try:
        from .plugins.web_tools import hot_search
        w = hot_search("baidu", 5)
        if w.get("ok") and w.get("items"):
            parts.append("百度热搜：" + "；".join(w["items"][:5]))
    except Exception:
        pass
    try:
        from . import schedule
        items = schedule.load()["items"]
        if items:
            parts.append("今天安排：" + "；".join((f"{i.get('start')} " if i.get('start') else "") + i.get("title", "") for i in items))
    except Exception:
        pass
    try:
        from .plugins.freeweather import weather
        wx = weather()
        if wx.get("ok"):
            parts.insert(0, f"{wx.get('city')}现在{wx.get('now')}，{wx.get('temp')}度，{wx.get('wind')}")
    except Exception:
        pass
    return "早上好，今日早报：" + "。".join(parts) if parts else "早上好，今日早报暂无内容。"


# -- price alerts ---------------------------------------------------------------
def add_alert(symbol="", name="", above=None, below=None):
    sym = (symbol or "").strip()
    if not sym:
        return {"ok": False, "error": "give a stock code (600519) or fund code (fund:161725)"}
    al = _load(ALERTS, [])
    aid = max([a.get("id", 0) for a in al] + [0]) + 1
    al.append({"id": aid, "symbol": sym, "name": name or "", "above": above, "below": below})
    _save(ALERTS, al)
    return {"ok": True, "alert": al[-1]}


def list_alerts():
    return {"ok": True, "alerts": _load(ALERTS, [])}


def remove_alert(aid=None):
    al = _load(ALERTS, [])
    left = [a for a in al if a.get("id") != aid]
    if len(left) == len(al):
        return {"ok": False, "error": f"no alert {aid}"}
    _save(ALERTS, left)
    return {"ok": True, "alerts": left}


def _quote(sym):
    from .plugins import web_tools, net_tools
    if sym.startswith("fund:") or sym.startswith("jj"):
        code = sym.split(":")[-1] if sym.startswith("fund:") else sym[2:]
        q = net_tools.fund_quote(code)
        if q.get("ok"):
            return {"name": q.get("name"), "price": float(q.get("nav") or 0)}
        return None
    q = web_tools.stock_quote(sym)
    if q.get("ok") and q.get("price") is not None:
        return {"name": q.get("name"), "price": float(q["price"])}
    return None


# -- repo watch -----------------------------------------------------------------
def set_watch(repo="shitoudaidi/GDDXX-Jarvis", hours=1, enabled=True):
    w = _load(WATCH, {})
    w.update({"repo": repo or w.get("repo", "shitoudaidi/GDDXX-Jarvis"), "hours": hours, "enabled": enabled})
    _save(WATCH, w)
    return {"ok": True, "watch": w}


def watch_status():
    return {"ok": True, "watch": _load(WATCH, {"repo": "shitoudaidi/GDDXX-Jarvis", "hours": 1, "enabled": False})}


def _latest_commit(repo):
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/commits?per_page=1", headers=UA)
    with urllib.request.urlopen(req, timeout=15) as r:
        arr = json.load(r)
    c = arr[0]
    return c["sha"], (c.get("commit", {}).get("message") or "").split("\n")[0][:80], c.get("commit", {}).get("committer", {}).get("date", "")


# -- the tick -------------------------------------------------------------------
def tick(service):
    """Called about once a minute from the voice service loop."""
    st = _load(STATE, {"done": {}, "alerts": {}})
    changed = False
    now = time.strftime("%H:%M")
    today = _today()

    # focus timer: stay quiet while it runs, say one line when it ends
    fx = _load(FOCUS, None)
    if fx and fx.get("until"):
        if time.time() < fx["until"]:
            return
        try:
            FOCUS.unlink()
        except Exception:
            pass
        service.speak_alone("Focus time is over, take a break.", "专注时间到，休息一下。")
        return

    # morning confirmation list (每日确认，一天一次)
    cf = _load(DATA / "confirm.json", None)
    if cf and cf.get("items") and st["done"].get("confirm") != today and now >= "08:30":
        lines = "；".join(str(i.get("text", "")) for i in cf["items"][:5])
        zh = f"今天有几件事想跟你确认：{lines}"
        if service.speak_alone(zh, zh):
            st["done"]["confirm"] = today
            changed = True

    # daily lines
    for r in _load(ROUTINES, []):
        if st["done"].get(str(r["id"])) == today:
            continue
        if now >= r.get("at", "00:00"):
            text = _brief_text() if r.get("kind") == "brief" else r.get("text", "")
            if text and service.speak_alone(text, text):
                st["done"][str(r["id"])] = today
                changed = True

    # price alerts
    for a in _load(ALERTS, []):
        q = _quote(a.get("symbol", ""))
        if not q:
            continue
        p = q["price"]
        side = "above" if (a.get("above") is not None and p >= a["above"]) else "below" if (a.get("below") is not None and p <= a["below"]) else None
        prev = st["alerts"].get(str(a["id"]))
        if side and side != prev:
            word = "涨到" if side == "above" else "跌到"
            msg = f"{q['name']}（{a['symbol']}）{word} {p:.2f} 了，提醒你一下。"
            if service.speak_alone(msg, msg):
                st["alerts"][str(a["id"])] = side
                changed = True
        elif side != prev:
            st["alerts"][str(a["id"])] = side
            changed = True

    # repo update watch (at most every `hours`)
    w = _load(WATCH, None)
    if w and w.get("enabled") and time.time() - float(w.get("checked") or 0) > float(w.get("hours", 1)) * 3600:
        w["checked"] = time.time()
        try:
            sha, msg, when = _latest_commit(w.get("repo", "shitoudaidi/GDDXX-Jarvis"))
            if not w.get("last"):
                w["last"] = sha
            elif sha != w["last"]:
                say = f"Jarvis 的代码仓库有新更新了：{msg}。要我帮你更新的话说一声。"
                if service.speak_alone(say, say):
                    w["last"] = sha
        except Exception:
            pass
        _save(WATCH, w)

    # idle auto-lock (config: auto_lock_minutes, 0 = off)
    try:
        from . import config
        m = int(config.get("auto_lock_minutes") or 0)
        if m > 0:
            from .plugins.system_plus import idle_seconds
            if idle_seconds() >= m * 60:
                import ctypes
                ctypes.windll.user32.LockWorkStation()
    except Exception:
        pass

    # health patrol: disk space / memory, at most once every 10 min, speaking at most once an hour
    hp = st.setdefault("health", {})
    if time.time() - float(hp.get("at") or 0) > 600:
        hp["at"] = time.time()
        try:
            import shutil
            import psutil
            msgs = []
            du = shutil.disk_usage("C:/")
            if du.free / du.total * 100 < 5:
                msgs.append(f"C 盘空间只剩 {du.free / 2 ** 30:.1f} GB")
            vm = psutil.virtual_memory()
            if vm.percent > 92:
                msgs.append(f"内存占用已经 {vm.percent:.0f}%")
            if msgs and time.time() - float(hp.get("said") or 0) > 3600:
                t = "系统提醒：" + "，".join(msgs)
                if service.speak_alone(t, t):
                    hp["said"] = time.time()
        except Exception:
            pass
        changed = True

    # inbox: files that landed in ~/.jarvis/uploads (phone / LAN uploads) — one line per batch
    try:
        up = DATA / "uploads"
        if up.is_dir():
            names = sorted(q.name for q in up.iterdir() if q.is_file())
            seen = st.setdefault("uploads", [])
            new_names = [n for n in names if n not in seen]
            if new_names:
                msg = f"收到 {len(new_names)} 个新文件：{'、'.join(new_names[:3])}" + (" 等" if len(new_names) > 3 else "")
                service.speak_alone(msg, msg)
                st["uploads"] = names[-200:]
                changed = True
    except Exception:
        pass

    # nightly digest: once a day after 22:00, say what today held
    if now >= "22:00" and st["done"].get("digest") != today:
        try:
            from . import memory as _mem
            conv = _mem._rows(_mem.CONV, [today])
            work = _mem._rows(_mem.WORK, [today])
            if conv or work:
                msg = f"今天记了 {len(conv)} 条对话和 {len(work)} 件事。"
                if service.speak_alone(msg, msg):
                    st["done"]["digest"] = today
                    changed = True
        except Exception:
            pass

    # new files in Downloads -> one line per batch (first run just records what is there)
    try:
        from pathlib import Path as _P
        dl = _P(os.path.expanduser("~/Downloads"))
        if dl.is_dir():
            names = sorted(q.name for q in dl.iterdir()
                           if q.is_file() and not q.name.endswith((".tmp", ".crdownload", ".part")))
            seen = st.get("downloads")
            if seen is None:
                st["downloads"] = names[-200:]
                changed = True
            else:
                fresh = [n for n in names if n not in seen]
                if fresh:
                    msg = f"下载文件夹里新增了 {len(fresh)} 个文件：{'、'.join(fresh[:3])}" + (" 等" if len(fresh) > 3 else "")
                    service.speak_alone(msg, msg)
                    st["downloads"] = names[-200:]
                    changed = True
    except Exception:
        pass

    if changed:
        _save(STATE, st)
