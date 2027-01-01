"""音乐 (music): search 网易云, play right inside the HUD with a now-playing card, control it by voice.

The HUD plays the stream with an <audio> element and shows cover / title / artist / progress; Jarvis can
pause, resume, stop, and play a song it found. Local files in ~/Music / ~/Downloads are a fallback when
the search fails or the request names a file.
"""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

AUDIO = {".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".wma"}
DIRS = [Path.home() / "Music", Path.home() / "Downloads"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
UI = None                    # set by the service: UI(msg) sends a message to the HUD


def bind(ctx):
    global UI
    UI = ctx.ui


def _ui(msg):
    if UI:
        try:
            UI(msg)
        except Exception:
            pass


def _get_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://music.163.com/"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def _search(query, limit=5):
    q = urllib.parse.quote(query)
    d = _get_json(f"https://music.163.com/api/search/get?s={q}&type=1&limit={limit}&offset=0")
    out = []
    for s in (d.get("result") or {}).get("songs") or []:
        album = s.get("album") or {}
        out.append({"id": s.get("id"), "name": s.get("name"),
                    "artist": " / ".join(a.get("name", "") for a in s.get("artists") or []),
                    "album": album.get("name") or "", "cover": album.get("picUrl") or "",
                    "duration": round((s.get("duration") or 0) / 1000)})
    return out


def _stream(song_id):
    return f"https://music.163.com/song/media/outer/url?id={song_id}.mp3"


def _local(query=""):
    q = (query or "").strip().lower()
    for d in DIRS:
        if not d.is_dir():
            continue
        for p in d.rglob("*"):
            if p.suffix.lower() in AUDIO and (not q or q in p.stem.lower()):
                return str(p)
    return ""


def music_search(query=""):
    """Search 网易云: what to play."""
    try:
        songs = _search(query or "热门")
    except Exception as e:
        return {"ok": False, "error": f"搜索失败: {e}"}
    return {"ok": True, "query": query, "songs": songs}


def play_music(query="", index=0):
    """Find a song and play it in the HUD; falls back to a local audio file."""
    songs = []
    if query:
        try:
            songs = _search(query)
        except Exception:
            songs = []
    if songs:
        i = max(0, min(int(index or 0), len(songs) - 1))
        s = songs[i]
        url = _stream(s["id"])
        _ui({"type": "music", "action": "play", "id": s["id"], "title": s["name"], "artist": s["artist"],
             "album": s.get("album", ""), "cover": s.get("cover", ""), "url": url, "duration": s.get("duration")})
        return {"ok": True, "playing": f"{s['name']} - {s['artist']}", "id": s["id"],
                "note": "HUD 里正在播放，显示封面和进度"}
    f = _local(query)
    if f:
        _ui({"type": "music", "action": "play", "title": Path(f).stem, "artist": "本地文件", "cover": "", "url": "", "file": f})
        return {"ok": True, "playing": Path(f).name, "local": True}
    return {"ok": False, "error": f"没找到「{query}」"}


def music_control(action="pause"):
    """pause / resume / stop the music playing in the HUD."""
    a = (action or "").strip().lower()
    if a not in ("pause", "resume", "stop"):
        return {"ok": False, "error": "action must be pause / resume / stop"}
    _ui({"type": "music", "action": a})
    return {"ok": True, "action": a}


TOOLS = [
    {"type": "function", "function": {
        "name": "play_music",
        "description": "放歌：按 query 搜网易云并在 HUD 里直接播放（显示封面/歌名/进度）；本地有同名音频文件也能放。",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "index": {"type": "integer"}}}}},
    {"type": "function", "function": {
        "name": "music_control",
        "description": "控制正在播放的音乐：action=pause / resume / stop。",
        "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["pause", "resume", "stop"]}},
                       "required": ["action"]}}},
    {"type": "function", "function": {
        "name": "music_search",
        "description": "只搜网易云歌单，不播放：返回命中的歌名/歌手/专辑。",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}},
]
FNS = {"play_music": play_music, "music_control": music_control, "music_search": music_search}
HINT = " 放歌 music use play_music; 暂停/继续/停止 use music_control; 只想看搜索结果 use music_search."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
