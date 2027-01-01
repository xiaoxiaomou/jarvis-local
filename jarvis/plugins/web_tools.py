"""Small no-key web tools: Bing search, translation (MyMemory), hot-search boards (Baidu / Douyin),
and A-share stock quotes (Eastmoney)."""
import html
import json
import re
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
_cache = {}


def _get(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _cached(key, ttl, fn):
    import time
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


# -- web search ------------------------------------------------------------
def web_search(query="", count=5):
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "empty query"}
    try:
        page = _get("https://www.bing.com/search?" + urllib.parse.urlencode({"q": q, "setlang": "zh-CN"}))
    except Exception as e:
        return {"ok": False, "error": str(e)}
    out = []
    for m in re.finditer(r'<li class="b_algo".*?</li>', page, re.S):
        block = m.group(0)
        a = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not a:
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", a.group(2))).strip()
        snip = re.search(r'<p[^>]*>(.*?)</p>', block, re.S)
        snippet = html.unescape(re.sub(r"<[^>]+>", "", snip.group(1))).strip() if snip else ""
        out.append({"title": title, "url": html.unescape(a.group(1)), "snippet": snippet[:300]})
        if len(out) >= max(1, min(int(count or 5), 10)):
            break
    if not out:
        return {"ok": False, "error": "no results parsed"}
    return {"ok": True, "query": q, "results": out}


# -- translation -----------------------------------------------------------
def translate_text(text="", target=""):
    t = (text or "").strip()
    if not t:
        return {"ok": False, "error": "empty text"}
    zh = bool(re.search(r"[\u4e00-\u9fff]", t))
    tgt = (target or ("en" if zh else "zh-CN")).strip()
    if tgt in ("zh", "cn", "chinese"):
        tgt = "zh-CN"
    src = "zh-CN" if zh and tgt != "zh-CN" else "en"
    if src == tgt:
        src = "en" if tgt != "en" else "zh-CN"
    url = "https://api.mymemory.translated.net/get?" + urllib.parse.urlencode({"q": t[:450], "langpair": f"{src}|{tgt}"})
    try:
        d = json.loads(_get(url))
        out = (d.get("responseData") or {}).get("translatedText", "")
        if not out:
            return {"ok": False, "error": d.get("responseStatus") or "no translation"}
        return {"ok": True, "from": src, "to": tgt, "text": out}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# -- hot search --------------------------------------------------------------
def hot_search(source="baidu", count=10):
    src = (source or "baidu").strip().lower()
    n = max(1, min(int(count or 10), 30))

    def baidu():
        d = json.loads(_get("https://top.baidu.com/api/board?platform=wise&tab=realtime", headers={"Referer": "https://www.baidu.com/"}))
        words = []

        def walk(o):
            if isinstance(o, dict):
                if isinstance(o.get("word"), str) and o["word"].strip():
                    words.append(o["word"].strip())
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(d.get("data", {}))
        return list(dict.fromkeys(words))[:n]

    def douyin():
        d = json.loads(_get("https://www.douyin.com/aweme/v1/web/hot/search/list/", headers={"Referer": "https://www.douyin.com/"}))
        return [w.get("word", "").strip() for w in (d.get("data", {}) or {}).get("word_list", []) if w.get("word")][:n]

    fns = {"baidu": baidu, "douyin": douyin}
    if src not in fns:
        return {"ok": False, "error": f"unknown source {source!r}; use baidu or douyin"}
    try:
        items = _cached("hot:" + src, 300, fns[src])
        return {"ok": True, "source": src, "items": items[:n]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# -- stock quotes ------------------------------------------------------------
def _tencent_code(sym):
    s = str(sym or "").strip().lower()
    if s.startswith(("sh", "sz", "bj")):
        code = re.sub(r"\D", "", s[2:])
        return (s[:2] + code) if len(code) == 6 else None
    s = re.sub(r"\D", "", s)
    if len(s) != 6:
        return None
    return ("sh" if s[0] in "569" else "sz") + s


def stock_quote(symbol=""):
    code = _tencent_code(symbol)
    if not code:
        return {"ok": False, "error": "give a 6-digit A-share code (600519, 000001) or sh/sz prefix"}
    try:
        raw = urllib.request.urlopen(urllib.request.Request(f"https://qt.gtimg.cn/q={code}", headers=UA), timeout=15).read().decode("gbk", "replace")
    except Exception as e:
        return {"ok": False, "error": str(e)}
    m = re.search(r'="([^"]*)"', raw)
    f = (m.group(1) if m else "").split("~")
    if len(f) < 35 or not f[3]:
        return {"ok": False, "error": f"no quote for {symbol}"}

    def fl(i):
        try:
            return float(f[i])
        except Exception:
            return None
    price, prev, pct = fl(3), fl(4), fl(32)
    return {"ok": True, "name": f[1], "code": f[2], "price": price, "change_pct": pct,
            "open": fl(5), "high": fl(33), "low": fl(34), "prev_close": prev,
            "volume_hands": fl(6)}


TOOLS = [
    {"type": "function", "function": {
        "name": "web_search",
        "description": "Search the web (Bing) and return the top results with title, URL and snippet. Use for news, "
                       "facts you are unsure of, or when the user asks to look something up.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"},
                                                           "count": {"type": "integer"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "translate_text",
        "description": "Translate text. Chinese text goes to English by default; anything else goes to Chinese. "
                       "Set target='en' or 'zh' to force a direction.",
        "parameters": {"type": "object", "properties": {"text": {"type": "string"},
                                                           "target": {"type": "string"}}, "required": ["text"]}}},
    {"type": "function", "function": {
        "name": "hot_search",
        "description": "Today's trending topics (热搜) from Baidu or Douyin.",
        "parameters": {"type": "object", "properties": {"source": {"type": "string", "enum": ["baidu", "douyin"]},
                                                           "count": {"type": "integer"}}}}},
    {"type": "function", "function": {
        "name": "stock_quote",
        "description": "Real-time A-share stock quote (price, change %, open/high/low). Give a 6-digit code.",
        "parameters": {"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]}}},
]
FNS = {"web_search": web_search, "translate_text": translate_text, "hot_search": hot_search, "stock_quote": stock_quote}
HINT = (" For looking things up use web_search; for translation use translate_text; hot topics use hot_search; "
        "A-share prices use stock_quote.")


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
