"""Local documents, video downloads and simple zip backups."""
import os
import time
import urllib.parse
import zipfile
from pathlib import Path

MAX_CHARS = 4000
SKIP_DIRS = {"node_modules", ".git", "venv", "__pycache__", "dist", "build", ".venv"}


def read_document(path=""):
    p = Path((path or "").strip().strip('"')).expanduser()
    if not p.exists():
        return {"ok": False, "error": f"no such file: {p}"}
    ext = p.suffix.lower()
    try:
        if ext in (".txt", ".md", ".csv", ".json", ".log", ".py", ".bat", ".ps1", ".ini"):
            text = p.read_text(encoding="utf-8", errors="replace")
            return {"ok": True, "path": str(p), "kind": ext[1:], "text": text[:MAX_CHARS]}
        if ext == ".pdf":
            from pypdf import PdfReader
            rd = PdfReader(str(p))
            pages = []
            for pg in rd.pages[:10]:
                t = pg.extract_text() or ""
                if t.strip():
                    pages.append(t.strip())
            text = "\n".join(pages)
            return {"ok": True, "path": str(p), "kind": "pdf", "pages": len(rd.pages), "text": text[:MAX_CHARS]}
        if ext in (".xlsx", ".xlsm"):
            from openpyxl import load_workbook
            wb = load_workbook(str(p), data_only=True, read_only=True)
            out = []
            for ws in wb.worksheets[:3]:
                out.append(f"## {ws.title}")
                for i, row in enumerate(ws.iter_rows(values_only=True)):
                    if i >= 30:
                        break
                    out.append(" | ".join("" if c is None else str(c) for c in row[:10]))
            wb.close()
            return {"ok": True, "path": str(p), "kind": "xlsx", "text": "\n".join(out)[:MAX_CHARS]}
        if ext == ".docx":
            import docx
            d = docx.Document(str(p))
            text = "\n".join(par.text for par in d.paragraphs if par.text.strip())
            return {"ok": True, "path": str(p), "kind": "docx", "text": text[:MAX_CHARS]}
        return {"ok": False, "error": f"unsupported file type {ext} (supported: txt, md, csv, json, pdf, xlsx, docx)"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:200]}


def download_video(url="", folder=""):
    u = (url or "").strip()
    if not u:
        return {"ok": False, "error": "give a video page URL"}
    out = Path(folder).expanduser() if folder else Path.home() / "Videos" / "Jarvis"
    out.mkdir(parents=True, exist_ok=True)
    try:
        import yt_dlp
    except Exception as e:
        return {"ok": False, "error": f"yt-dlp missing: {e}"}
    opts = {"outtmpl": str(out / "%(title).80s.%(ext)s"), "format": "bestvideo[height<=1080]+bestaudio/best",
            "merge_output_format": "mp4", "noplaylist": True, "quiet": True, "no_warnings": True, "socket_timeout": 30}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(u, download=True)
            return {"ok": True, "title": info.get("title"), "file": ydl.prepare_filename(info), "folder": str(out)}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


def backup_folder(src="", dest=""):
    s = Path((src or "").strip().strip('"')).expanduser()
    if not s.is_dir():
        return {"ok": False, "error": f"not a folder: {s}"}
    d = Path(dest).expanduser() if dest else Path.home() / "Documents" / "Jarvis-Backups"
    d.mkdir(parents=True, exist_ok=True)
    name = f"{s.name}-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    target = d / name
    n, total = 0, 0
    try:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
            for dirpath, dirnames, filenames in os.walk(s):
                dirnames[:] = [x for x in dirnames if x not in SKIP_DIRS]
                for f in filenames:
                    fp = Path(dirpath) / f
                    try:
                        if fp.stat().st_size > 500 * 1048576:
                            continue
                        z.write(fp, str(fp.relative_to(s.parent)))
                        n += 1
                        total += fp.stat().st_size
                    except Exception:
                        continue
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}
    return {"ok": True, "zip": str(target), "files": n, "mb": round(total / 1048576, 1)}


TOOLS = [
    {"type": "function", "function": {
        "name": "read_document",
        "description": "Read the text of a local file: txt/md/csv/json, PDF (first pages), Excel .xlsx, Word .docx. "
                       "Use when the user gives a file path to summarise, search or explain.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "download_video",
        "description": "Download a video page (Bilibili, Douyin, YouTube, ...) to this computer with yt-dlp. "
                       "folder defaults to ~/Videos/Jarvis.",
        "parameters": {"type": "object", "properties": {"url": {"type": "string"}, "folder": {"type": "string"}}, "required": ["url"]}}},
    {"type": "function", "function": {
        "name": "backup_folder",
        "description": "Zip a folder (skipping node_modules/.git/venv) as a dated backup, default to ~/Documents/Jarvis-Backups.",
        "parameters": {"type": "object", "properties": {"src": {"type": "string"}, "dest": {"type": "string"}}, "required": ["src"]}}},
]
FNS = {"read_document": read_document, "download_video": download_video, "backup_folder": backup_folder}
HINT = " For 文档内容 use read_document; 下载视频 use download_video; 备份文件夹 use backup_folder."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
