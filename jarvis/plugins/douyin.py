"""Douyin (抖音) public data: the hot-search board. No login or signature is needed for this one."""
import json
import time
import os
import re
import urllib.request

HOMEDIR = __import__("pathlib").Path(os.path.expanduser("~"))

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
ENDPOINTS = [
    "https://aweme-hl.snssdk.com/aweme/v1/hot/search/list/",
    "https://www.douyin.com/aweme/v1/web/hot/search/list/?device_platform=webapp&aid=6383&channel=channel_pc_web&detail_list=1",
]
_cache = {}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.douyin.com/",
                                               "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=15).read())


def hot(limit=10):
    """Douyin's hot-search list: [{rank, word, hot, link}] — live, refreshed every few minutes."""
    n = max(1, min(int(limit or 10), 50))
    hit = _cache.get("hot")
    if hit and time.time() - hit[0] < 300:
        rows = hit[1]
    else:
        rows = []
        for u in ENDPOINTS:
            try:
                d = _get(u)
                ws = (d.get("data") or {}).get("word_list") or d.get("word_list") or []
                if ws:
                    rows = ws
                    break
            except Exception:
                continue
        if not rows:
            return {"ok": False, "error": "抖音热榜接口暂时取不到"}
        _cache["hot"] = (time.time(), rows)
    out = []
    for i, w in enumerate(rows[:n], 1):
        sid = w.get("sentence_id") or w.get("group_id") or ""
        out.append({"rank": i, "word": w.get("word") or "", "hot": w.get("hot_value") or 0,
                    "link": f"https://www.douyin.com/hot/{sid}" if sid else "",
                    "label": w.get("label") or ""})
    return {"ok": True, "count": len(out), "list": out}


def hot_summary(limit=10):
    r = hot(limit)
    if not r.get("ok"):
        return r
    return {"ok": True, "text": "\n".join(f"{x['rank']}. {x['word']}（{x['hot']}）" for x in r["list"])}


# -- one video from a link -------------------------------------------------
MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")


def _open(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": MOBILE_UA, "Referer": "https://www.douyin.com/"})
    return urllib.request.urlopen(req, timeout=timeout)


def _aweme_id(url):
    u = (url or "").strip()
    if not u:
        return ""
    if not u.startswith("http"):
        u = "https://" + u
    m = re.search(r"/(?:video|note|slides)/(\d{15,20})", u) or re.search(r"(\d{15,20})", u)
    if m:
        return m.group(1)
    try:                                          # short link v.douyin.com/xxxx -> follow the redirect
        r = _open(u, 15)
        got = r.geturl()
        m = re.search(r"/(?:video|note|slides)/(\d{15,20})", got) or re.search(r"(\d{15,20})", got)
        if m:
            return m.group(1)
    except Exception:
        pass
    return ""


def link(url, download=False):
    """A Douyin share link (v.douyin.com/… or www.douyin.com/video/<id>) -> the video's public info."""
    aid = _aweme_id(url)
    if not aid:
        return {"ok": False, "error": "链接里没找到视频 id"}
    try:
        html = _open(f"https://www.iesdouyin.com/share/video/{aid}/").read().decode("utf-8", "replace")
        m = re.search(r"_ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>", html, re.S)
        if not m:
            return {"ok": False, "error": "分享页没有数据（可能要登录或链接是图文/直播）"}
        j = json.loads(m.group(1))
        page = (j.get("loaderData") or {}).get("video_(id)/page") or {}
        items = (page.get("videoInfoRes") or {}).get("item_list") or []
        if not items:
            return {"ok": False, "error": "这条链接不是普通视频（可能图文或已删除）"}
        it = items[0]
        au = it.get("author") or {}
        st = it.get("statistics") or {}
        v = it.get("video") or {}
        addr = (v.get("play_addr") or {}).get("url_list") or []
        url_play = (addr[0] if addr else "").replace("playwm", "play")
        cover = (((v.get("cover") or {}).get("url_list") or [""])[0])
        out = {"ok": True, "aweme_id": it.get("aweme_id") or aid, "desc": it.get("desc") or "",
               "author": {"nickname": au.get("nickname") or "", "unique_id": au.get("unique_id") or "",
                          "follower": (au.get("follower_count") or 0)},
               "stats": {"like": st.get("digg_count") or 0, "comment": st.get("comment_count") or 0,
                         "share": st.get("share_count") or 0, "collect": st.get("collect_count") or 0},
               "duration_s": round((v.get("duration") or 0) / 1000, 1),
               "create_time": it.get("create_time") or 0,
               "play_url": url_play, "cover": cover,
               "link": f"https://www.douyin.com/video/{it.get('aweme_id') or aid}"}
        if download and url_play:
            d = HOMEDIR / ".jarvis" / "downloads"
            d.mkdir(parents=True, exist_ok=True)
            target = d / f"douyin_{out['aweme_id']}.mp4"
            try:
                with _open(url_play, 120) as r, open(target, "wb") as f:
                    f.write(r.read())
                out["file"] = str(target)
            except Exception as e:
                out["download_error"] = str(e)
        return out
    except Exception as e:
        return {"ok": False, "error": f"取抖音视频信息失败: {e}"}


TOOLS = [
    {"type": "function", "function": {
        "name": "douyin_hot",
        "description": "抖音热榜 (Douyin hot search list, public, no login): ranked words with heat values and links. "
                       "limit = how many entries (default 10).",
        "parameters": {"type": "object", "properties": {"limit": {"type": "integer"}}}}},
    {"type": "function", "function": {
        "name": "douyin_video",
        "description": "Read a Douyin video from a share link (v.douyin.com/… or www.douyin.com/video/<id>): title/desc, "
                       "author, likes/comments/shares, duration and the no-watermark mp4 URL. Set download=true to save "
                       "the mp4 to ~/.jarvis/downloads so it can be transcribed with transcribe_audio.",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string"}, "download": {"type": "boolean"}}, "required": ["url"]}}},
]
FNS = {"douyin_hot": hot, "douyin_hot_summary": hot_summary, "douyin_video": link}
HINT = " 抖音热榜 use douyin_hot; 某条抖音链接(标题/作者/点赞/下载) use douyin_video (download=true → transcribe_audio)."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
