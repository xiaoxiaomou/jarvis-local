"""PC control: volume / media keys, lock screen, opening apps, folders and web pages, clipboard.

Windows only in practice (uses user32 key events and LockWorkStation); elsewhere the actions report why they failed.
"""
import ctypes
import os
import subprocess
import time
import webbrowser
from pathlib import Path

VK = {"volume_up": 0xAF, "volume_down": 0xAE, "mute": 0xAD,
      "play_pause": 0xB3, "next_track": 0xB0, "prev_track": 0xB1}
NAMES = {"volume_up": "调大音量", "volume_down": "调小音量", "mute": "静音", "lock": "锁屏",
         "play_pause": "播放/暂停", "next_track": "下一首", "prev_track": "上一首", "open": "打开"}


def _press(vk, times=1):
    u = ctypes.windll.user32
    for _ in range(max(1, min(times, 30))):
        u.keybd_event(vk, 0, 0, 0)
        u.keybd_event(vk, 0, 2, 0)
        time.sleep(0.03)


def _shortcuts():
    roots = [Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
             Path(os.environ.get("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs"]
    out = []
    for r in roots:
        if r.is_dir():
            out += list(r.rglob("*.lnk"))
    return out


ALIASES = {"记事本": "notepad.exe", "notepad": "notepad.exe", "计算器": "calc.exe", "calculator": "calc.exe",
           "画图": "mspaint.exe", "任务管理器": "taskmgr.exe", "资源管理器": "explorer.exe", "cmd": "cmd.exe"}
APP_EXE = {"微信": [r"C:\Program Files\Tencent\Weixin\Weixin.exe", r"C:\Program Files\Tencent\WeChat\WeChat.exe"],
           "wechat": [r"C:\Program Files\Tencent\Weixin\Weixin.exe", r"C:\Program Files\Tencent\WeChat\WeChat.exe"],
           "weixin": [r"C:\Program Files\Tencent\Weixin\Weixin.exe", r"C:\Program Files\Tencent\WeChat\WeChat.exe"]}
UWP = {"计算器": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App",
       "记事本": "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"}
BAD_WORDS = ("卸载", "uninstall", "修复", "repair", "readme", "帮助", "help")


def _open(target):
    t = (target or "").strip()
    if not t:
        return {"ok": False, "error": "nothing to open"}
    if t.startswith(("http://", "https://")) or t.startswith("ms-settings:"):
        webbrowser.open(t)
        return {"ok": True, "opened": t}
    if t.lower().endswith((".com", ".cn", ".net", ".org", ".io", ".ai")):
        webbrowser.open("https://" + t)
        return {"ok": True, "opened": "https://" + t}
    p = Path(t).expanduser()
    if p.exists():
        os.startfile(str(p))
        return {"ok": True, "opened": str(p)}
    low = t.lower()
    hits = []
    for lnk in _shortcuts():
        stem = lnk.stem
        s = stem.lower()
        if low in s and not any(b in s for b in BAD_WORDS):
            rank = 0 if s == low else 1 if s.startswith(low) else 2
            hits.append((rank, len(stem), lnk))
    if hits:
        hits.sort(key=lambda x: (x[0], x[1]))
        best = hits[0][2]
        os.startfile(str(best))
        return {"ok": True, "opened": best.stem}
    for exe in APP_EXE.get(low, APP_EXE.get(t, [])):
        if Path(exe).exists():
            subprocess.Popen([exe])
            return {"ok": True, "opened": exe}
    if t in UWP:
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + UWP[t]])
        return {"ok": True, "opened": t}
    exe = ALIASES.get(low) or ALIASES.get(t)
    if exe:
        import shutil
        if shutil.which(exe):
            subprocess.Popen([exe])
        else:
            subprocess.Popen(["cmd", "/c", "start", "", exe])
        return {"ok": True, "opened": exe}
    return {"ok": False, "error": f"could not find an app, folder or page called {t}"}


def control(action="", times=1, target=""):
    a = (action or "").strip().lower()
    if a in VK:
        _press(VK[a], int(times or 1))
        return {"ok": True, "action": a, "times": int(times or 1)}
    if a == "lock":
        ctypes.windll.user32.LockWorkStation()
        return {"ok": True, "action": "lock"}
    if a == "open":
        return _open(target)
    if a == "clipboard_read":
        return clipboard_read()
    if a == "clipboard_write":
        return clipboard_write(target)
    return {"ok": False, "error": f"unknown action {action!r}; use one of {sorted(NAMES) + ['clipboard_read', 'clipboard_write']}"}


def clipboard_read(**_):
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"], capture_output=True, text=True, timeout=10)
        return {"ok": True, "text": (p.stdout or "").strip()[:4000]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def clipboard_write(text=""):
    text = text or ""
    try:
        env = dict(os.environ, JARVIS_CLIP=text)
        subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $env:JARVIS_CLIP"],
                       capture_output=True, text=True, timeout=10, env=env)
        return {"ok": True, "copied": len(text)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


_HIST_FILE = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".jarvis" / "clipboard_history.json"
_hist_started = False


def _win_clip_text():
    import ctypes
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    if not u.OpenClipboard(None):
        return ""
    try:
        h = u.GetClipboardData(13)   # CF_UNICODETEXT
        if not h:
            return ""
        p = k.GlobalLock(h)
        try:
            return ctypes.wstring_at(p)
        finally:
            k.GlobalUnlock(h)
    except Exception:
        return ""
    finally:
        u.CloseClipboard()


def _hist_add(text):
    import json
    try:
        try:
            data = json.loads(_HIST_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = []
        if data and data[-1].get("text") == text:
            return
        data.append({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "text": text[:2000]})
        data = data[-30:]
        _HIST_FILE.parent.mkdir(parents=True, exist_ok=True)
        _HIST_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def _clip_poll():
    last = ""
    while True:
        time.sleep(1.5)
        try:
            t = (_win_clip_text() or "").strip()
            if t and t != last and len(t) < 4000:
                last = t
                _hist_add(t)
        except Exception:
            pass


def clipboard_history(action="list", count=10):
    import json
    global _hist_started
    if not _hist_started:
        import threading
        _hist_started = True
        threading.Thread(target=_clip_poll, daemon=True).start()
    if (action or "list").strip().lower() == "clear":
        try:
            _HIST_FILE.unlink(missing_ok=True)
        except Exception:
            pass
        return {"ok": True, "cleared": True}
    try:
        data = json.loads(_HIST_FILE.read_text(encoding="utf-8"))
    except Exception:
        data = []
    n = max(1, min(int(count or 10), 30))
    return {"ok": True, "history": list(reversed(data[-n:]))}


TOOL = {"type": "function", "function": {
    "name": "control_pc",
    "description": "Control the user's Windows PC: volume_up / volume_down (times=how many steps), mute, "
                   "play_pause / next_track / prev_track (media keys), lock screen, open an app, folder or URL "
                   "(target='微信' / 'G:\\project' / 'https://...'), clipboard_read (read what the user copied), "
                   "clipboard_write (copy target text to the clipboard).",
    "parameters": {"type": "object", "properties": {
        "action": {"type": "string", "enum": ["volume_up", "volume_down", "mute", "play_pause", "next_track",
                                             "prev_track", "lock", "open", "clipboard_read", "clipboard_write"]},
        "times": {"type": "integer", "description": "repeat count for volume steps (default 1)"},
        "target": {"type": "string", "description": "what to open, or the text to copy for clipboard_write"}},
        "required": ["action"]}}}
TOOL_HIST = {"type": "function", "function": {
    "name": "clipboard_history",
    "description": "Recent clipboard history (what the user copied lately). action=list (default) or clear.",
    "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["list", "clear"]},
                                                       "count": {"type": "integer"}}}}}

HINT = " For PC actions (音量、静音、锁屏、播放/暂停、打开程序或网址、剪贴板) use control_pc; 剪贴板历史用 clipboard_history."


def provide():
    return [(TOOL, control), (TOOL_HIST, clipboard_history)], HINT
