"""Windows housekeeping: power actions (with confirmation), tidying a folder, finding files, and Jarvis autostart."""
import os
import shutil
import subprocess
import time
from pathlib import Path

CATS = {
    "图片": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".svg", ".ico", ".tiff"},
    "文档": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv", ".rtf", ".epub"},
    "压缩包": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
    "视频": {".mp4", ".mov", ".mkv", ".avi", ".wmv", ".flv", ".webm", ".ts"},
    "音频": {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".wma"},
    "安装包": {".exe", ".msi"},
}
STARTUP = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup"
VBS_NAME = "Jarvis.vbs"
BAT = Path(r"G:\project\jarvis\start-jarvis.bat")


def power_action(action="", delay=30, confirm=False):
    a = (action or "").strip().lower()
    if a not in ("shutdown", "restart", "sleep", "cancel"):
        return {"ok": False, "error": "action must be shutdown / restart / sleep / cancel"}
    if a == "cancel":
        subprocess.run(["shutdown", "/a"], capture_output=True)
        return {"ok": True, "action": "cancel"}
    if not confirm:
        return {"ok": False, "need_confirm": True,
                "message": f"about to {a} this PC; ask the user to confirm, then call again with confirm=true and a whole "
                           f"number of seconds for delay (default {delay})"}
    d = max(1, min(int(delay or 30), 3600))
    if a == "shutdown":
        subprocess.run(["shutdown", "/s", "/t", str(d)], capture_output=True)
    elif a == "restart":
        subprocess.run(["shutdown", "/r", "/t", str(d)], capture_output=True)
    elif a == "sleep":
        subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], capture_output=True)
    return {"ok": True, "action": a, "delay_seconds": d if a != "sleep" else 0}


def _downloads():
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Downloads"


def _manifest(kind, rows):
    """Keep a record of what a file-making tool did so it can be undone (权限分级: 可逆操作留备份)."""
    try:
        import json, time
        d = Path.home() / ".jarvis" / "backups"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{kind}-{time.strftime('%Y%m%d-%H%M%S')}.json"
        f.write_text(json.dumps({"kind": kind, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "rows": rows},
                                ensure_ascii=False, indent=1), encoding="utf-8")
        return f
    except Exception:
        return None


def organize_files(folder="", confirm=False):
    root = Path(folder).expanduser() if folder else _downloads()
    if not root.is_dir():
        return {"ok": False, "error": f"not a folder: {root}"}
    from .. import guard
    g = guard.check(str(root), "write")
    if not g["ok"]:
        return {"ok": False, "error": f"blocked by the permission guard: {g['reason']}"}
    plan = []
    for p in root.iterdir():
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        cat = next((k for k, v in CATS.items() if ext in v), "其他")
        plan.append((p, cat))
    if not plan:
        return {"ok": True, "folder": str(root), "moved": 0, "note": "nothing to organise"}
    counts = {}
    for _, c in plan:
        counts[c] = counts.get(c, 0) + 1
    if not confirm:
        return {"ok": True, "folder": str(root), "dry_run": True, "counts": counts,
                "files": [f"{c}/{p.name}" for p, c in plan[:15]],
                "message": "nothing moved yet; show the user this plan and call again with confirm=true"}
    moved = 0
    done = []
    for p, cat in plan:
        try:
            d = root / cat
            d.mkdir(exist_ok=True)
            target = d / p.name
            i = 1
            while target.exists():
                target = d / f"{p.stem}_{i}{p.suffix}"
                i += 1
            shutil.move(str(p), str(target))
            moved += 1
            done.append({"from": str(p), "to": str(target)})
        except Exception:
            continue
    mf = _manifest("organize", done)
    return {"ok": True, "folder": str(root), "moved": moved, "counts": counts,
            "backup": str(mf) if mf else ""}


def find_files(query="", folder="", limit=20):
    q = (query or "").strip().lower()
    if not q:
        return {"ok": False, "error": "give part of a file or folder name to search for"}
    base = Path(folder).expanduser() if folder else Path(os.environ.get("USERPROFILE", str(Path.home())))
    hits, checked = [], 0
    skip = {"AppData", "node_modules", ".git", "venv", "Windows", "$Recycle.Bin", "AppData.Local"}
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in skip and not d.startswith(".")]
        checked += 1
        for f in filenames:
            if q in f.lower():
                hits.append(str(Path(dirpath) / f))
                if len(hits) >= max(1, min(int(limit or 20), 50)):
                    return {"ok": True, "query": q, "hits": hits, "truncated": True}
        if checked > 20000:
            break
    return {"ok": True, "query": q, "hits": hits}


def clean_temp(confirm=False):
    import tempfile
    root = Path(tempfile.gettempdir())
    files = [p for p in root.rglob("*") if p.is_file()]
    total = 0
    for p in files:
        try:
            total += p.stat().st_size
        except Exception:
            pass
    if not confirm:
        return {"ok": True, "dry_run": True, "folder": str(root), "files": len(files),
                "mb": round(total / 1048576, 1),
                "message": "nothing deleted yet; ask the user to confirm, then call again with confirm=true "
                           "(this also empties the Recycle Bin)"}
    n, freed = 0, 0
    for p in files:
        try:
            sz = p.stat().st_size
            p.unlink()
            n += 1
            freed += sz
        except Exception:
            continue
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"],
                       capture_output=True, timeout=60)
    except Exception:
        pass
    return {"ok": True, "deleted": n, "mb": round(freed / 1048576, 1), "note": "Recycle Bin emptied"}


def jarvis_startup(action="status"):
    a = (action or "status").strip().lower()
    f = STARTUP / VBS_NAME
    if a == "enable":
        try:
            STARTUP.mkdir(parents=True, exist_ok=True)
            body = 'Set s = CreateObject("WScript.Shell")\ns.Run """' + str(BAT) + '""", 0, False\n'
            f.write_text(body, encoding="utf-8")
            return {"ok": True, "enabled": True, "path": str(f)}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    if a == "disable":
        try:
            f.unlink(missing_ok=True)
            return {"ok": True, "enabled": False}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    return {"ok": True, "enabled": f.exists(), "path": str(f)}


def undo_organize(backup=""):
    """Move the files back where organize_files took them from (uses the newest manifest if none is given)."""
    import json
    d = Path.home() / ".jarvis" / "backups"
    if not backup:
        files = sorted(d.glob("organize-*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
        if not files:
            return {"ok": False, "error": "no organize backup found"}
        backup = str(files[0])
    try:
        rows = json.loads(Path(backup).read_text(encoding="utf-8")).get("rows", [])
    except Exception as e:
        return {"ok": False, "error": str(e)}
    back = 0
    for r in rows:
        try:
            if Path(r["to"]).exists() and not Path(r["from"]).exists():
                shutil.move(r["to"], r["from"])
                back += 1
        except Exception:
            continue
    return {"ok": True, "moved_back": back, "backup": backup}


TOOLS = [
    {"type": "function", "function": {
        "name": "power_action",
        "description": "Shut down, restart or sleep this PC (or cancel a pending shutdown). ALWAYS confirm with the user "
                       "first: the first call with confirm=false is rejected and you then ask the user; only call again "
                       "with confirm=true when they clearly agreed. delay = seconds before shutdown/restart.",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["shutdown", "restart", "sleep", "cancel"]},
            "delay": {"type": "integer"}, "confirm": {"type": "boolean"}}, "required": ["action"]}}},
    {"type": "function", "function": {
        "name": "organize_files",
        "description": "Tidy a folder (default: Downloads) by moving files into subfolders 图片 / 文档 / 压缩包 / 视频 / 音频 / "
                       "安装包 / 其他. Without confirm=true it only returns the plan; call again with confirm=true to move.",
        "parameters": {"type": "object", "properties": {"folder": {"type": "string"}, "confirm": {"type": "boolean"}}}}},
    {"type": "function", "function": {
        "name": "find_files",
        "description": "Search this computer for files whose name contains the query (under the user folder unless a folder is given).",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "folder": {"type": "string"},
                                                           "limit": {"type": "integer"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "jarvis_startup",
        "description": "Check / enable / disable starting Jarvis automatically when Windows starts.",
        "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["status", "enable", "disable"]}}}}},
    {"type": "function", "function": {
        "name": "clean_temp",
        "description": "Delete temporary files (%TEMP%) and empty the Recycle Bin. Without confirm=true it only reports "
                       "how much would be freed; ask the user, then call again with confirm=true.",
        "parameters": {"type": "object", "properties": {"confirm": {"type": "boolean"}}}}},
    {"type": "function", "function": {
        "name": "undo_organize",
        "description": "Move the files back where organize_files took them from (uses the newest backup manifest, or "
                       "the path returned by organize_files as backup).",
        "parameters": {"type": "object", "properties": {"backup": {"type": "string"}}}}},
]
FNS = {"power_action": power_action, "organize_files": organize_files, "find_files": find_files,
       "jarvis_startup": jarvis_startup, "clean_temp": clean_temp, "undo_organize": undo_organize}
HINT = " For 关机/重启/睡眠 use power_action (confirm with the user first); 整理文件夹 use organize_files; 找文件 use find_files; 开机自启用 jarvis_startup."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
