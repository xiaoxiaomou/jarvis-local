"""Permission guard (权限门控): a path check that runs before anything Jarvis does writes or deletes.

Rules, after the reversibility idea from sh1ranY/jarvis:
  * never touch a secret / credential location (ssh keys, browser profiles, Jarvis's own config and token)
  * never run a destructive file operation on a system folder (Windows, Program Files, AppData itself)
  * anything else is fine: organising and temp cleaning are reversible and keep a backup manifest
"""
import os
from pathlib import Path

HOME = Path.home()

# directories a delete / move may never walk into
SECRET_PARTS = (
    ".ssh", ".gnupg", ".capy", ".aws", ".azure", ".kube",
    "appdata\\roaming\\microsoft\\windows", "appdata\\local\\microsoft\\windows",
    "appdata\\roaming\\mozilla", "appdata\\local\\google\\chrome",
    "appdata\\roaming\\microsoft\\credentials",
)
SECRET_FILES = ("config.json", "lan_token.txt", "auth.json", "oauth_creds.json", "id_rsa", "id_ed25519")
SYSTEM_DIRS = ("windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
               "system volume information", "appdata")


def _norm(p):
    try:
        return str(Path(p).expanduser().resolve()).lower().replace("/", "\\")
    except Exception:
        return str(p).lower().replace("/", "\\")


def check(path, action="write"):
    """-> {'ok': bool, 'reason': str}. action is 'write' (move/rename) or 'delete'."""
    n = _norm(path)
    if not n:
        return {"ok": False, "reason": "empty path"}
    for s in SECRET_PARTS:
        if s in n:
            return {"ok": False, "reason": f"secret location ({s})"}
    if n.rsplit("\\", 1)[-1] in SECRET_FILES and ".jarvis" in n:
        return {"ok": False, "reason": "Jarvis's own credentials"}
    for d in SYSTEM_DIRS:
        if n.endswith("\\" + d) or ("\\" + d + "\\") in n:
            return {"ok": False, "reason": f"system folder ({d})"}
    if n in (str(HOME).lower().replace("/", "\\"), "c:", "c:\\"):
        return {"ok": False, "reason": "the whole home or drive"}
    return {"ok": True, "reason": ""}


def guard_tool(action="check", path="", op="delete"):
    """Tool form: check a path before a delete or move."""
    if action in ("check", "verify"):
        r = check(path, op)
        return {"ok": r["ok"], "path": path, "action": op, **({} if r["ok"] else {"reason": r["reason"]})}
    return {"ok": False, "error": "use action=check"}


TOOLS = [
    {"type": "function", "function": {
        "name": "guard_check",
        "description": "检查某个路径是否允许删除/移动（权限门控）：action=check, path, op=delete|write。返回 ok 与 reason。",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["check"]}, "path": {"type": "string"},
            "op": {"type": "string", "enum": ["delete", "write"]}}, "required": ["action", "path"]}}},
]
FNS = {"guard_check": guard_tool}
HINT = " 删除/移动前检查路径是否安全 use guard_check."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
