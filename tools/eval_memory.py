"""Retrieval eval for Jarvis memory, with a fixed question set so ranking changes can be measured.

  python tools/eval_memory.py build     # write ~/.jarvis/eval_memory.json (20 fixed questions)
  python tools/eval_memory.py           # recall@5 against that set (default 20)
  python tools/eval_memory.py build 30  # more questions

Each question is the first 8 characters of a real line, the expected answer is the line itself.
"""
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from jarvis import memory   # noqa: E402

EVAL = Path.home() / ".jarvis" / "eval_memory.json"


def build(n=20):
    rows = [r for r in memory._rows(memory.CONV) if (r.get("zh") or r.get("en") or "").strip()]
    random.seed(7)
    sample = random.sample(rows, min(n, len(rows)))
    items = []
    for r in sample:
        text = (r.get("zh") or r.get("en") or "").strip()
        if len(text) < 6:
            continue
        items.append({"q": text[:8], "expect": text[:30]})
    EVAL.parent.mkdir(parents=True, exist_ok=True)
    EVAL.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"built {len(items)} questions -> {EVAL}")


def run():
    if not EVAL.exists():
        print("no question set yet; run: python tools/eval_memory.py build")
        return
    items = json.loads(EVAL.read_text(encoding="utf-8"))
    ok = 0
    for it in items:
        res = memory.search(it["q"], limit=5)
        found = any(it["expect"] in (f.get("said") or "") or it["expect"] in json.dumps(f, ensure_ascii=False)
                    for f in res.get("found", []))
        ok += 1 if found else 0
    print(f"recall@5 = {ok}/{len(items)}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        build(int(sys.argv[2]) if len(sys.argv) > 2 else 20)
    else:
        run()
