"""Coding agents on this PC: what Codex, Claude Code, Pi and Hermes have been working on.

Reads the local session files those tools keep under the user profile (read-only, nothing is uploaded):
    codex   ~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-*.jsonl
    claude  ~/.claude/projects/<project>/*.jsonl
    pi      ~/.pi/agent/sessions/<project>/*.jsonl
    hermes  ~/.hermes/logs/*.log  (Hermes keeps no per-session transcript here)
    qwen    ~/.qwen/projects/<project>/*.jsonl
    iflow   ~/.iflow/projects/<project>/*.jsonl
"""
import json
import os
import time
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
MAX_FILES = 400          # newest session files inspected per tool
MAX_BYTES = 40 * 1024 * 1024   # stop reading one session file past this


def _ago(ts):
    d = max(0, int(time.time() - ts))
    if d < 60:
        return "刚刚"
    if d < 3600:
        return f"{d // 60} 分钟前"
    if d < 86400:
        return f"{d // 3600} 小时前"
    return f"{d // 86400} 天前"


def _text_of(content):
    if isinstance(content, str):
        return content.strip()
    parts = []
    if isinstance(content, list):
        for it in content:
            if isinstance(it, dict) and it.get("type") in ("text", "input_text", "output_text"):
                t = it.get("text") or ""
                if t.strip():
                    parts.append(t.strip())
    return " ".join(parts).strip()


def _parse(path):
    """-> {cwd, title, last_user, last_assistant, messages} from one session file."""
    cwd = title = last_user = last_assistant = ""
    n = 0
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i > 40000:
                    break
                if '"cwd"' in line and not cwd:
                    try:
                        cwd = json.loads(line).get("cwd") or (json.loads(line).get("payload") or {}).get("cwd") or ""
                    except Exception:
                        pass
                if '"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                t = d.get("type")
                if t == "session_meta":
                    p = d.get("payload") or {}
                    cwd = p.get("cwd") or cwd
                    continue
                role = txt = ""
                if t == "response_item":
                    p = d.get("payload") or {}
                    role = p.get("role") or ""
                    txt = _text_of(p.get("content"))
                elif "message" in d or t == "message":
                    m = d.get("message") or d
                    role = m.get("role") or ""
                    txt = _text_of(m.get("content"))
                if role not in ("user", "assistant") or not txt:
                    continue
                if role == "user" and txt.lstrip().startswith("<system-reminder>"):
                    continue          # background notifications are not what the person asked
                n += 1
                if role == "user":
                    last_user = txt
                    title = title or txt
                else:
                    last_assistant = txt
    except Exception:
        pass
    cut = lambda s, k=400: s if len(s) <= k else s[:k] + "…"
    return {"cwd": cwd, "title": cut(title, 120), "last_user": cut(last_user), "last_assistant": cut(last_assistant),
            "messages": n}


def _sid(tool, p):
    """The id the tool's own CLI takes with --resume."""
    stem = p.stem
    if tool == "codex":
        return stem[-36:] if len(stem) >= 36 else stem
    if tool == "pi" and "_" in stem:
        return stem.rsplit("_", 1)[-1]
    return stem


def _files(patterns, limit=MAX_FILES):
    out = []
    for pat in patterns:
        try:
            out += list((HOME).glob(pat))
        except Exception:
            pass
    out = [p for p in out if p.is_file()]
    out.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return out[:limit]


def _sessions(tool, limit):
    tool = tool.lower()
    if tool == "codex":
        fs = _files([".codex/sessions/*/*/*/*.jsonl"])
    elif tool == "claude":
        fs = _files([".claude/projects/*/*.jsonl"])
    elif tool == "pi":
        fs = _files([".pi/agent/sessions/*/*.jsonl"])
    elif tool == "qwen":
        fs = _files([".qwen/projects/*/*.jsonl"])
    elif tool == "iflow":
        fs = _files([".iflow/projects/*/*.jsonl"])
    elif tool == "hermes":
        fs = _files([".hermes/logs/*.log"])
    else:
        return []
    out = []
    for p in fs[:limit]:
        st = p.stat()
        if tool == "hermes":
            out.append({"tool": "hermes", "file": p.name, "ago": _ago(st.st_mtime), "mtime": st.st_mtime,
                        "cwd": "", "title": "Hermes 日志", "last_user": "", "last_assistant": "",
                        "size_kb": round(st.st_size / 1024)})
            continue
        info = _parse(p)
        if not info["messages"] and not info["last_user"]:
            continue
        out.append({"tool": tool, "file": p.name, "session_id": _sid(tool, p), "ago": _ago(st.st_mtime),
                    "mtime": st.st_mtime, "cwd": info["cwd"],
                    **{k: info[k] for k in ("title", "last_user", "last_assistant")}})
    return out


def _running(tool):
    """PIDs of the tool's own processes (by executable name, or a node CLI whose path names the tool)."""
    try:
        import psutil
    except Exception:
        return []
    t = (tool or "").lower()
    exe = {"codex": ("codex.exe", "codex-windows-sandbox-service.exe"),
           "claude": ("claude.exe",), "pi": ("pi.exe",), "hermes": ("hermes.exe", "hermes-agent.exe"),
           "qwen": ("qwen.exe",), "iflow": ("iflow.exe",)}.get(t, (t + ".exe",))
    nodekeys = {"codex": ("codex",), "claude": ("claude-code", "claude"), "pi": ("node_modules/pi", "pi-cli"),
                "hermes": ("hermes-web-ui", "hermes-agent"), "qwen": ("qwen-code",), "iflow": ("iflow",)}.get(t, (t,))
    hits = []
    for pr in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            nm = (pr.info["name"] or "").lower()
            cl = " ".join(pr.info["cmdline"] or []).lower()
        except Exception:
            continue
        if nm in exe:
            hits.append(pr.info["pid"])
        elif nm.startswith(("node", "bun", "deno", "python", "pythonw")) and any(k in cl for k in nodekeys):
            if nm.startswith("python") and "proxy.py" in cl:
                continue
            hits.append(pr.info["pid"])
    return hits


def coding_continue(tool="claude", prompt="继续", session_id="", cwd="", dry_run=False):
    """Ask a coding agent to keep working: resumes its last (or the given) session with a new prompt,
    running the CLI in the background and logging its output under ~/.jarvis/coding_runs/."""
    import subprocess
    t = (tool or "").strip().lower()
    rows = _sessions(t, 10) if session_id == "" else _sessions(t, 20)
    row = None
    for r in rows:
        if session_id and r.get("session_id") == session_id:
            row = r
            break
    row = row or (rows[0] if rows else None)
    if not row:
        return {"ok": False, "error": f"没有找到 {t} 的会话"}
    sid = session_id or row.get("session_id") or ""
    where = cwd or row.get("cwd") or str(HOME)
    pr = (prompt or "继续").strip()
    if t == "claude":
        cmd = ["claude", "--print", "--resume", sid, pr]
    elif t == "codex":
        cmd = ["codex", "exec", "resume", sid, pr]
    elif t == "pi":
        cmd = ["pi", "-p", "--session", sid, pr]
    elif t == "hermes":
        cmd = ["hermes", "--resume", sid, "-z", pr]
    elif t == "qwen":
        cmd = ["qwen", "--resume", sid, "-p", pr]
    elif t == "iflow":
        cmd = ["iflow", "--resume", sid, "-p", pr]
    else:
        return {"ok": False, "error": f"不支持的编程工具: {t}"}
    if dry_run:
        return {"ok": True, "dry_run": True, "cmd": cmd, "cwd": where, "session_id": sid}
    runs = HOME / ".jarvis" / "coding_runs"
    runs.mkdir(parents=True, exist_ok=True)
    log = runs / f"{t}-{time.strftime('%Y%m%d-%H%M%S')}.log"
    try:
        f = open(log, "w", encoding="utf-8", errors="replace")
        kw = {"cwd": where, "stdout": f, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
        proc = subprocess.Popen(cmd, shell=(os.name == "nt"), **kw)
    except Exception as e:
        return {"ok": False, "error": str(e), "cmd": cmd}
    return {"ok": True, "tool": t, "session_id": sid, "cwd": where, "prompt": pr, "pid": proc.pid,
            "log": str(log), "note": "在后台运行；稍后可以用 coding_runs 查看输出"}


def coding_runs(tool="", limit=3):
    """Output of the background coding_continue runs, newest first."""
    runs = HOME / ".jarvis" / "coding_runs"
    fs = sorted(runs.glob(f"{tool or '*'}-*.log"), key=lambda x: x.stat().st_mtime, reverse=True)[:max(1, min(int(limit or 3), 10))]
    out = []
    for f in fs:
        try:
            t = f.read_text(encoding="utf-8", errors="replace")[-1500:]
        except Exception:
            t = ""
        out.append({"file": f.name, "ago": _ago(f.stat().st_mtime), "tail": t})
    return {"ok": True, "runs": out}


def coding_status(tool="", limit=1):
    """What the coding agents on this PC are working on right now / most recently."""
    tools = ["codex", "claude", "pi", "hermes", "qwen", "iflow"]
    if tool and tool.lower() in tools:
        tools = [tool.lower()]
    elif tool:
        tools = [t for t in tools if tool.lower() in t] or tools
    out = {}
    for t in tools:
        sess = _sessions(t, max(1, min(int(limit or 1), 10)))
        run = _running(t)
        if not sess and not run:
            continue
        out[t] = {"running": run, "sessions": sess}
    if not out:
        return {"ok": False, "error": "没有找到任何编程工具的会话记录（codex / claude / pi / hermes / qwen / iflow）"}
    return {"ok": True, "agents": out}


def coding_sessions(tool="codex", limit=5, grep=""):
    """Recent sessions of one coding agent, newest first, optionally filtered by a keyword."""
    t = (tool or "codex").strip().lower()
    n = max(1, min(int(limit or 5), 20))
    rows = _sessions(t, n * 3 if grep else n)
    if grep:
        g = grep.strip().lower()
        rows = [r for r in rows if g in (r.get("title") + r.get("last_user") + r.get("last_assistant")).lower()][:n]
    return {"ok": True, "tool": t, "count": len(rows), "sessions": rows}


def coding_pause(tool, resume=False, confirm=False):
    """Freeze (or resume) a coding agent's processes: they stay alive, just stop working."""
    t = (tool or "").strip().lower()
    pids = _running(t)
    if not pids:
        return {"ok": False, "error": f"没有发现 {t} 的进程"}
    if not confirm:
        return {"ok": False, "need_confirm": True, "tool": t, "pids": pids,
                "message": "confirm with the user, then call again with confirm=true"}
    from . import system_plus as sp
    done = []
    for pid in pids:
        try:
            sp._nt_process(pid, bool(resume))
            done.append({"pid": pid, "ok": True})
        except Exception as e:
            done.append({"pid": pid, "ok": False, "error": str(e)})
    return {"ok": True, "tool": t, "action": "resume" if resume else "suspend", "affected": done}


def _describe(r):
    where = r.get("cwd") or ""
    parts = [f"{r['ago']}"]
    if where:
        parts.append(Path(where).name or where)
    if r.get("last_user"):
        parts.append("问：" + " ".join(r["last_user"].split())[:120])
    if r.get("last_assistant"):
        parts.append("答：" + " ".join(r["last_assistant"].split())[:160])
    return " | ".join(parts)


def _chat(self_):
    """One-line-per-agent summary the model can speak directly."""
    return None


TOOLS = [
    {"type": "function", "function": {
        "name": "coding_status",
        "description": "What the local coding agents (codex, claude, pi, hermes, qwen, iflow) are doing: whether their "
                       "process is running and their most recent session (working folder, last question, last answer). "
                       "tool = one of codex/claude/pi/hermes/qwen/iflow or empty for all; limit = sessions per tool.",
        "parameters": {"type": "object", "properties": {
            "tool": {"type": "string"}, "limit": {"type": "integer"}}}}},
    {"type": "function", "function": {
        "name": "coding_pause",
        "description": "Freeze a coding agent's running process(es) (codex/claude/pi/hermes/qwen/iflow) without killing "
                       "them — they stay alive but stop working. resume=false suspends, resume=true lets them run again. "
                       "Without confirm=true it only lists the PIDs; confirm with the user first.",
        "parameters": {"type": "object", "properties": {
            "tool": {"type": "string"}, "resume": {"type": "boolean"}, "confirm": {"type": "boolean"}},
            "required": ["tool"]}}},
    {"type": "function", "function": {
        "name": "coding_continue",
        "description": "Tell a coding agent (claude/codex/pi/hermes/qwen/iflow) to keep working: resumes its latest "
                       "session (or session_id) with a prompt like 继续, runs the CLI in the background and writes the "
                       "output to ~/.jarvis/coding_runs. Use when the user says 让 claude 继续 / 继续做任务.",
        "parameters": {"type": "object", "properties": {
            "tool": {"type": "string", "enum": ["claude", "codex", "pi", "hermes", "qwen", "iflow"]},
            "prompt": {"type": "string"}, "session_id": {"type": "string"}, "cwd": {"type": "string"},
            "dry_run": {"type": "boolean"}}, "required": ["tool"]}}},
    {"type": "function", "function": {
        "name": "coding_runs",
        "description": "Read the output of background coding_continue runs (claude/codex/pi/hermes) — what the agent "
                       "replied after being told to continue.",
        "parameters": {"type": "object", "properties": {
            "tool": {"type": "string"}, "limit": {"type": "integer"}}}}},
    {"type": "function", "function": {
        "name": "coding_sessions",
        "description": "List recent sessions of one coding agent: tool = codex / claude / pi / hermes / qwen / iflow, "
                       "limit (default 5), grep = optional keyword to filter by.",
        "parameters": {"type": "object", "properties": {
            "tool": {"type": "string", "enum": ["codex", "claude", "pi", "hermes", "qwen", "iflow"]},
            "limit": {"type": "integer"}, "grep": {"type": "string"}}, "required": ["tool"]}}},
]
FNS = {"coding_status": coding_status, "coding_sessions": coding_sessions, "coding_pause": coding_pause,
       "coding_continue": coding_continue, "coding_runs": coding_runs}
HINT = (" User asks what their coding tools (codex/pi/hermes/claude/qwen) are working on → call coding_status "
        "; 暂停某工具但进程保留 → coding_pause (tool, resume=false/true, confirm=true after asking) "
        "; 让某工具继续做任务 → coding_continue (tool, prompt e.g. 继续); its output → coding_runs "
        "(tool empty = all); specific agent history → coding_sessions. 不要编造, 用返回的 last_user / last_assistant.")


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
