"""音乐 (music): play a local audio file, or open a 网易云 search page when nothing is on disk."""
import os
import urllib.parse
import webbrowser
from pathlib import Path

AUDIO = {".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".wma"}
DIRS = [Path.home() / "Music", Path.home() / "Downloads"]


def _find(query=""):
    q = (query or "").strip().lower()
    hits = []
    for d in DIRS:
        if not d.is_dir():
            continue
        for p in d.rglob("*"):
            if p.suffix.lower() in AUDIO and (not q or q in p.stem.lower()):
                hits.append(str(p))
    return hits


def music_list(query="", limit=20):
    hits = _find(query)
    return {"ok": True, "count": len(hits), "files": hits[:max(1, min(int(limit or 20), 50))]}


def play_music(query=""):
    hits = _find(query)
    if not hits:
        q = (query or "热门").strip()
        webbrowser.open("https://music.163.com/#/search/m/?s=" + urllib.parse.quote(q))
        return {"ok": True, "note": f"本地没找到「{q}」的音乐，已在浏览器打开网易云搜索"}
    try:
        os.startfile(hits[0])                      # the default player opens it
        return {"ok": True, "playing": hits[0], "count": len(hits)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


TOOLS = [
    {"type": "function", "function": {
        "name": "play_music",
        "description": "播放音乐：query 为空=放本地找到的第一首；本地找不到就打开网易云搜索页。"
                       "暂停/下一首/上一首用 control_pc 的 play_pause / next_track / prev_track。",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "music_list",
        "description": "列出本地（Music / Downloads）找到的音乐文件，可按 query 过滤。",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}}}}},
]
FNS = {"play_music": play_music, "music_list": music_list}
HINT = " 播放音乐 use play_music; 本地有哪些音乐 use music_list; 暂停/下一首 use control_pc."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
