"""Media tools: screenshot (+ OCR), local speech-to-text of an audio file, and reading a web page's text."""
import re
import time
import urllib.request
from pathlib import Path

from ..paths import DATA

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
SHOTS = DATA / "shots"
_ocr = None
_asr = None


def take_screenshot(ocr=True):
    try:
        from PIL import ImageGrab
        SHOTS.mkdir(parents=True, exist_ok=True)
        p = SHOTS / ("shot-" + time.strftime("%Y%m%d-%H%M%S") + ".png")
        im = ImageGrab.grab()
        im.save(str(p))
    except Exception as e:
        return {"ok": False, "error": str(e)}
    out = {"ok": True, "path": str(p), "size": [im.width, im.height]}
    if ocr:
        try:
            global _ocr
            if _ocr is None:
                from rapidocr_onnxruntime import RapidOCR
                _ocr = RapidOCR()
            res, _ = _ocr(str(p))
            lines = [r[1] for r in (res or []) if r and len(r) > 1 and r[1]]
            out["text"] = "\n".join(lines)[:3000]
        except Exception as e:
            out["ocr_error"] = str(e)[:200]
    return out


def _load_wav(path):
    """(samples float32 mono at 16 kHz) from almost any audio/video file."""
    import numpy as np
    from scipy.signal import resample_poly
    p = Path(path).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"no such file: {p}")
    try:
        import soundfile as sf
        x, sr = sf.read(str(p), dtype="float32")
    except Exception:
        # non-wav (mp3, m4a, mp4...): convert with the bundled ffmpeg first
        import subprocess, tempfile
        import imageio_ffmpeg
        tmp = Path(tempfile.gettempdir()) / "jarvis-stt.wav"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", str(p), "-ac", "1", "-ar", "16000", str(tmp)],
                       capture_output=True, timeout=120)
        import soundfile as sf
        x, sr = sf.read(str(tmp), dtype="float32")
    x = np.asarray(x, dtype=np.float32)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != 16000:
        from math import gcd
        g = gcd(16000, sr)
        x = resample_poly(x, 16000 // g, sr // g).astype(np.float32)
    return x


def transcribe_audio(path=""):
    t = (path or "").strip().strip('"')
    if not t:
        return {"ok": False, "error": "give the path of an audio or video file"}
    try:
        samples = _load_wav(t)
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}
    try:
        global _asr
        if _asr is None:
            from .. import models
            _asr = models.asr(threads=4, lang="zh")   # SenseVoice handles zh / en / ja / ko / yue
        st = _asr.create_stream()
        st.accept_waveform(16000, samples)
        _asr.decode_stream(st)
        text = re.sub(r"<\|[^|]*\|>", "", st.result.text).strip()
        return {"ok": True, "text": text, "seconds": round(len(samples) / 16000, 1)}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


def read_url(url=""):
    u = (url or "").strip()
    if not u:
        return {"ok": False, "error": "empty url"}
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    try:
        req = urllib.request.Request(u, headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read(2_000_000)
            ctype = r.headers.get("Content-Type", "")
        if "html" not in ctype.lower() and b"<html" not in raw[:200].lower():
            return {"ok": False, "error": f"not an HTML page ({ctype})"}
        html = raw.decode("utf-8", "replace")
        html = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html)
        title = re.search(r"(?is)<title[^>]*>(.*?)</title>", html)
        text = re.sub(r"(?s)<[^>]+>", " ", html)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"&amp;", "&", text)
        text = re.sub(r"&#\d+;|&[a-z]+;", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return {"ok": True, "url": u, "title": (title.group(1).strip() if title else ""), "text": text[:4000]}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


TOOLS = [
    {"type": "function", "function": {
        "name": "take_screenshot",
        "description": "Take a screenshot of the screen, save it to ~/.jarvis/shots and (by default) run OCR to return the "
                       "text on screen. Use when the user says 截屏 / 截图 / 看看屏幕上写了什么.",
        "parameters": {"type": "object", "properties": {"ocr": {"type": "boolean"}}}}},
    {"type": "function", "function": {
        "name": "transcribe_audio",
        "description": "Transcribe an audio or video file on this computer to text (offline, SenseVoice). Give the full path.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "read_url",
        "description": "Fetch a web page and return its title and main text (first ~4000 characters). Use after web_search "
                       "when a snippet is not enough, or when the user gives a link to read/summarise.",
        "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
]
FNS = {"take_screenshot": take_screenshot, "transcribe_audio": transcribe_audio, "read_url": read_url}
HINT = " For 截屏/读取屏幕文字 use take_screenshot; to transcribe a recording use transcribe_audio; to read a web page use read_url."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
