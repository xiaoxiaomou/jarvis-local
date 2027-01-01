"""Obsidian: search, read, append and create notes straight in the markdown vault, and open them in the app.

The vault is found from Obsidian's own config (%APPDATA%\\obsidian\\obsidian.json, the vault marked open), else the
usual G:\\Obsidian Vault. Everything is plain file access, so no extra plugin or API key is needed.
"""
import json
import os
import time
import urllib.parse
import webbrowser
from pathlib import Path

SKIP = {".obsidian", ".trash", ".git", "node_modules"}
_cache = {"at": 0, "vault": None}


def vault():
    if _cache["vault"] and time.time() - _cache["at"] < 60:
        return _cache["vault"]
    v = None
    try:
        cfg = json.loads((Path(os.environ.get("APPDATA", "")) / "obsidian" / "obsidian.json").read_text(encoding="utf-8"))
        vaults = list((cfg.get("vaults") or {}).values())
        vs = [x for x in vaults if x.get("open")] or vaults
        if vs and Path(vs[0].get("path", "")).is_dir():
            v = Path(vs[0]["path"])
    except Exception:
        pass
    if v is None:
        for cand in (Path(r"G:\Obsidian Vault"), Path.home() / "Obsidian Vault"):
            if cand.is_dir():
                v = cand
                break
    _cache.update(at=time.time(), vault=v)
    return v


def _notes():
    v = vault()
    if not v:
        return []
    out = []
    for p in v.rglob("*.md"):
        if any(part in SKIP for part in p.parts):
            continue
        out.append(p)
    return out


def _rel(p):
    v = vault()
    try:
        return str(p.relative_to(v)).replace("\\", "/")
    except Exception:
        return p.name


def obsidian_search(query="", count=8):
    q = (query or "").strip().lower()
    if not q:
        return {"ok": False, "error": "give a search word"}
    if not vault():
        return {"ok": False, "error": "no Obsidian vault found"}
    hits = []
    for p in _notes():
        title = p.stem
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if q in title.lower() or q in text.lower():
            i = text.lower().find(q)
            snip = text[max(0, i - 40): i + 100].replace("\n", " ") if i >= 0 else ""
            score = (0 if q in title.lower() else 1, len(text))
            hits.append((score, {"note": _rel(p)[:-3], "title": title, "snippet": snip.strip(), "size": len(text)}))
    hits.sort(key=lambda x: x[0])
    return {"ok": True, "query": q, "results": [h[1] for h in hits[:max(1, min(int(count or 8), 20))]]}


def _find_note(name):
    n = (name or "").strip().replace("\\", "/").lower().removesuffix(".md")
    if not n:
        return None
    notes = _notes()
    for p in notes:
        if _rel(p)[:-3].lower() == n:
            return p
    for p in notes:
        if p.stem.lower() == n:
            return p
    for p in notes:
        if n in p.stem.lower():
            return p
    return None


def obsidian_read(note=""):
    p = _find_note(note)
    if not p:
        return {"ok": False, "error": f"no note matching {note!r}"}
    t = p.read_text(encoding="utf-8", errors="replace")
    return {"ok": True, "note": _rel(p)[:-3], "text": t[:4000]}


def obsidian_append(note="", text=""):
    p = _find_note(note)
    if not p:
        return {"ok": False, "error": f"no note matching {note!r}"}
    if not (text or "").strip():
        return {"ok": False, "error": "nothing to append"}
    with open(p, "a", encoding="utf-8") as f:
        sep = "" if p.read_text(encoding="utf-8", errors="replace").endswith("\n") else "\n"
        f.write(sep + text.strip() + "\n")
    return {"ok": True, "note": _rel(p)[:-3], "appended": True}


def obsidian_create(title="", text="", folder=""):
    t = (title or "").strip()
    if not t:
        return {"ok": False, "error": "give a note title"}
    v = vault()
    if not v:
        return {"ok": False, "error": "no Obsidian vault found"}
    t = t.replace("/", "-").replace("\\", "-")
    base = v / folder if folder else (v / "收件箱" if (v / "收件箱").is_dir() else v)
    base.mkdir(parents=True, exist_ok=True)
    p = base / (t if t.endswith(".md") else t + ".md")
    if p.exists():
        with open(p, "a", encoding="utf-8") as f:
            f.write("\n" + (text or "").strip() + "\n")
        return {"ok": True, "note": _rel(p)[:-3], "appended": True}
    p.write_text((text or "").strip() + "\n", encoding="utf-8")
    return {"ok": True, "note": _rel(p)[:-3], "created": True}


def obsidian_open(note=""):
    p = _find_note(note)
    if not p:
        return {"ok": False, "error": f"no note matching {note!r}"}
    v = vault()
    uri = "obsidian://open?vault=" + urllib.parse.quote(v.name) + "&file=" + urllib.parse.quote(_rel(p)[:-3])
    webbrowser.open(uri)
    return {"ok": True, "opened": _rel(p)[:-3]}


def obsidian_daily(text=""):
    """Append one line to today's daily note (每日笔记/YYYY-MM-DD.md, created when missing)."""
    t = (text or "").strip()
    if not t:
        return {"ok": False, "error": "give the text to record"}
    v = vault()
    if not v:
        return {"ok": False, "error": "no Obsidian vault found"}
    folder = v / "每日笔记"
    folder.mkdir(exist_ok=True)
    day = time.strftime("%Y-%m-%d")
    p = folder / f"{day}.md"
    header = "" if p.exists() else f"# {day}\n\n"
    with open(p, "a", encoding="utf-8") as f:
        f.write(header + "- " + time.strftime("%H:%M ") + t.replace("\n", "\n  ") + "\n")
    return {"ok": True, "note": _rel(p)[:-3]}


def obsidian_related(note="", count=10):
    """Notes linked from this note ([[wikilinks]]) plus notes that link back to it."""
    p = _find_note(note)
    if not p:
        return {"ok": False, "error": f"no note matching {note!r}"}
    text = p.read_text(encoding="utf-8", errors="replace")
    import re
    links = [m.strip().split("|")[0].split("#")[0] for m in re.findall(r"\[\[([^\]]+)\]\]", text)]
    out, seen = [], set()
    for l in links:
        q = _find_note(l)
        if q and q != p and q not in seen:
            seen.add(q)
            out.append(_rel(q)[:-3])
    if len(out) < count:
        title = p.stem.lower()
        for q in _notes():
            if q == p or q in seen:
                continue
            try:
                t2 = q.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            if f"[[{title}" in t2.lower() or f"[[{p.stem}" in t2:
                seen.add(q)
                out.append(_rel(q)[:-3])
            if len(out) >= count:
                break
    return {"ok": True, "note": _rel(p)[:-3], "related": out[:max(1, count)]}


TOOLS = [
    {"type": "function", "function": {
        "name": "obsidian_search",
        "description": "Search the user's Obsidian vault (note titles and content). Returns matching notes with a snippet.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "count": {"type": "integer"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "obsidian_read",
        "description": "Read an Obsidian note by its title (or part of the path).",
        "parameters": {"type": "object", "properties": {"note": {"type": "string"}}, "required": ["note"]}}},
    {"type": "function", "function": {
        "name": "obsidian_append",
        "description": "Append text to an existing Obsidian note (by title).",
        "parameters": {"type": "object", "properties": {"note": {"type": "string"}, "text": {"type": "string"}}, "required": ["note", "text"]}}},
    {"type": "function", "function": {
        "name": "obsidian_create",
        "description": "Create a new Obsidian note (or append if it already exists). Default folder: 收件箱 if present.",
        "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "text": {"type": "string"}, "folder": {"type": "string"}}, "required": ["title"]}}},
    {"type": "function", "function": {
        "name": "obsidian_open",
        "description": "Open a note in the Obsidian app.",
        "parameters": {"type": "object", "properties": {"note": {"type": "string"}}, "required": ["note"]}}},
    {"type": "function", "function": {
        "name": "obsidian_daily",
        "description": "Quick capture: append a time-stamped line to today's daily note (每日笔记/YYYY-MM-DD.md).",
        "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}},
    {"type": "function", "function": {
        "name": "obsidian_related",
        "description": "Find notes related to a note: its [[wikilinks]] and notes that link back to it.",
        "parameters": {"type": "object", "properties": {"note": {"type": "string"}, "count": {"type": "integer"}}, "required": ["note"]}}},
]
FNS = {"obsidian_search": obsidian_search, "obsidian_read": obsidian_read, "obsidian_append": obsidian_append,
       "obsidian_create": obsidian_create, "obsidian_open": obsidian_open,
       "obsidian_daily": obsidian_daily, "obsidian_related": obsidian_related}
HINT = " For Obsidian notes (笔记/知识库/obsidian) use obsidian_search, obsidian_read, obsidian_append, obsidian_create, obsidian_open."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
