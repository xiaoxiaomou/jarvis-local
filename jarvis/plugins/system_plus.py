"""System extras: process management and idle auto-lock settings (Windows)."""
import ctypes

from .. import config

PROTECTED = {"system", "system idle process", "registry", "smss.exe", "csrss.exe", "wininit.exe", "services.exe",
             "lsass.exe", "winlogon.exe", "explorer.exe", "fontdrvhost.exe", "dwm.exe", "memory compression"}


def idle_seconds():
    """Seconds since the last keyboard / mouse input."""

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
    return (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) / 1000.0


def process_manager(action="top", count=10, query="", pid=None, name="", confirm=False):
    import psutil
    a = (action or "top").strip().lower()
    n = max(1, min(int(count or 10), 30))
    if a == "top":
        rows = []
        for p in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                rows.append((p.info["memory_info"].rss, p.info["pid"], p.info["name"]))
            except Exception:
                continue
        rows.sort(reverse=True)
        total = psutil.virtual_memory().total
        return {"ok": True, "top": [{"name": nm, "pid": i, "mem_mb": round(m / 1048576), "pct": round(m / total * 100, 1)}
                                    for m, i, nm in rows[:n]]}
    if a == "find":
        q = (query or name or "").strip().lower()
        if not q:
            return {"ok": False, "error": "give a process name (query)"}
        hits = [{"pid": p.info["pid"], "name": p.info["name"]} for p in psutil.process_iter(["pid", "name"])
                if q in (p.info["name"] or "").lower()]
        return {"ok": True, "query": q, "processes": hits[:30]}
    if a == "kill":
        targets = []
        if pid:
            try:
                targets = [psutil.Process(int(pid))]
            except Exception as e:
                return {"ok": False, "error": str(e)}
        else:
            q = (name or query or "").strip().lower()
            if not q:
                return {"ok": False, "error": "give pid or name"}
            targets = [p for p in psutil.process_iter(["pid", "name"]) if q in (p.info["name"] or "").lower()]
        targets = [t for t in targets if (t.name() or "").lower() not in PROTECTED]
        if not targets:
            return {"ok": False, "error": "no matching process (or it is protected)"}
        listing = [{"pid": t.pid, "name": t.name()} for t in targets]
        if not confirm:
            return {"ok": False, "need_confirm": True, "targets": listing,
                    "message": "ask the user to confirm, then call again with confirm=true"}
        done = []
        for t in targets:
            try:
                t.terminate()
                done.append({"pid": t.pid, "name": t.name()})
            except Exception as e:
                done.append({"pid": t.pid, "name": t.name(), "error": str(e)})
        return {"ok": True, "killed": done}
    return {"ok": False, "error": "action must be top / find / kill"}


def auto_lock(action="status", minutes=None):
    cur = int(config.get("auto_lock_minutes") or 0)
    a = (action or "status").strip().lower()
    if a == "set" and minutes is not None:
        config.update(auto_lock_minutes=max(0, int(minutes)))
        return {"ok": True, "auto_lock_minutes": int(minutes)}
    if a == "disable":
        config.update(auto_lock_minutes=0)
        return {"ok": True, "auto_lock_minutes": 0}
    if a == "enable":
        return {"ok": True, "auto_lock_minutes": cur or 15, "note": "use action=set with minutes to choose the idle time"}
    return {"ok": True, "auto_lock_minutes": cur}


def _nt_process(pid, resume):
    """Pause (or resume) a process without killing it: it stays alive, just stops running."""
    import ctypes
    from ctypes import wintypes
    PROCESS_SUSPEND_RESUME = 0x0800
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(PROCESS_SUSPEND_RESUME, False, int(pid))
    if not h:
        raise OSError(f"OpenProcess({pid}) failed: {ctypes.get_last_error()}")
    try:
        fn = ctypes.windll.ntdll.NtResumeProcess if resume else ctypes.windll.ntdll.NtSuspendProcess
        st = fn(h)
        if st != 0:
            raise OSError(f"Nt{'Resume' if resume else 'Suspend'}Process({pid}) -> {st:#x}")
    finally:
        k32.CloseHandle(h)


def suspend_process(action="suspend", pid=None, name="", query="", confirm=False):
    """Suspend (freeze) or resume processes. They stay alive — memory intact — just stop executing."""
    import psutil
    act = (action or "suspend").strip().lower()
    if act not in ("suspend", "resume", "pause"):
        return {"ok": False, "error": "action must be suspend / resume"}
    resume = act == "resume"
    if pid:
        try:
            targets = [psutil.Process(int(pid))]
        except Exception as e:
            return {"ok": False, "error": str(e)}
    else:
        q = (name or query or "").strip().lower()
        if not q:
            return {"ok": False, "error": "give pid or name"}
        targets = []
        for pr in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                joined = ((pr.info["name"] or "") + " " + " ".join(pr.info["cmdline"] or [])).lower()
            except Exception:
                continue
            if q in joined:
                targets.append(pr)
        targets = [t for t in targets if (t.name() or "").lower() not in PROTECTED and t.pid != psutil.Process().pid]
    if not targets:
        return {"ok": False, "error": "no matching process (or it is protected)"}
    listing = [{"pid": t.pid, "name": t.name()} for t in targets]
    if not confirm:
        return {"ok": False, "need_confirm": True, "targets": listing,
                "message": "confirm with the user, then call again with confirm=true"}
    done = []
    for t in targets:
        try:
            _nt_process(t.pid, resume)
            done.append({"pid": t.pid, "name": t.name()})
        except Exception as e:
            done.append({"pid": t.pid, "name": t.name(), "error": str(e)})
    return {"ok": True, "action": act, "affected": done}


TOOLS = [
    {"type": "function", "function": {
        "name": "process_manager",
        "description": "Inspect or end processes on this PC: action=top (biggest memory users), find (query/name), "
                       "kill (pid or name; ask the user first — without confirm=true it only lists the targets).",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["top", "find", "kill"]},
            "count": {"type": "integer"}, "query": {"type": "string"}, "name": {"type": "string"},
            "pid": {"type": "integer"}, "confirm": {"type": "boolean"}}, "required": ["action"]}}},
    {"type": "function", "function": {
        "name": "auto_lock",
        "description": "Lock Windows automatically after N idle minutes (keyboard/mouse). action=status / set (minutes) / "
                       "disable; 0 turns it off.",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["status", "set", "disable", "enable"]},
            "minutes": {"type": "integer"}}}}},
    {"type": "function", "function": {
        "name": "suspend_process",
        "description": "Freeze or resume processes without killing them: action=suspend (pause; the process stays alive "
                       "but does nothing) or resume, by pid or name/query. Without confirm=true it only lists targets.",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["suspend", "resume"]},
            "pid": {"type": "integer"}, "name": {"type": "string"}, "query": {"type": "string"},
            "confirm": {"type": "boolean"}}, "required": ["action"]}}},
]
FNS = {"process_manager": process_manager, "auto_lock": auto_lock, "suspend_process": suspend_process}
HINT = " For 进程/内存占用 use process_manager; 自动锁屏 use auto_lock; 暂停/继续某个程序(不杀) use suspend_process."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
