"""健康记录 (lightweight health log): you say how you slept or weighed, Jarvis keeps a daily record and sums it up."""
import json
import time

from ..paths import DATA

HEALTH = DATA / "health.jsonl"


def _rows():
    out = []
    try:
        for line in HEALTH.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    except Exception:
        pass
    return out


def health_log(weight=None, sleep=None, steps=None, mood="", note=""):
    row = {"t": time.strftime("%Y-%m-%d %H:%M")}
    for k, v in (("weight", weight), ("sleep", sleep), ("steps", steps)):
        if v is not None:
            row[k] = v
    if mood:
        row["mood"] = mood
    if note:
        row["note"] = note
    if len(row) == 1:
        return {"ok": False, "error": "give at least one of weight / sleep / steps / mood / note"}
    DATA.mkdir(parents=True, exist_ok=True)
    with open(HEALTH, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"ok": True, "saved": row}


def health_summary(days=7):
    cut = time.strftime("%Y-%m-%d", time.localtime(time.time() - int(days or 7) * 86400))
    rows = [r for r in _rows() if str(r.get("t", ""))[:10] >= cut]
    if not rows:
        return {"ok": True, "days": int(days or 7), "count": 0, "note": "还没有健康记录"}
    first = rows[0]
    last = rows[-1]
    out = {"ok": True, "days": int(days or 7), "count": len(rows)}
    for k in ("weight", "sleep", "steps"):
        vals = [r[k] for r in rows if isinstance(r.get(k), (int, float))]
        if vals:
            out[k] = {"first": vals[0], "last": vals[-1], "avg": round(sum(vals) / len(vals), 1)}
    return out


TOOLS = [
    {"type": "function", "function": {
        "name": "health_log",
        "description": "记一条健康数据：体重 weight(kg)、睡眠 sleep(小时)、步数 steps、心情 mood、备注 note，至少给一个。",
        "parameters": {"type": "object", "properties": {
            "weight": {"type": "number"}, "sleep": {"type": "number"}, "steps": {"type": "integer"},
            "mood": {"type": "string"}, "note": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "health_summary",
        "description": "汇总最近 N 天的健康记录（默认 7 天）。",
        "parameters": {"type": "object", "properties": {"days": {"type": "integer"}}}}},
]
FNS = {"health_log": health_log, "health_summary": health_summary}
HINT = " 健康记录（体重/睡眠/步数）use health_log / health_summary."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
