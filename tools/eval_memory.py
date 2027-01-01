"""Small retrieval eval for Jarvis memory: take recent lines, query the middle chunk, check if they come back.

Run with  python tools/eval_memory.py [n]
The point (from sh1ranY/jarvis) is to keep a fixed check list so a ranking change is measured, not guessed.
"""
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from jarvis import memory   # noqa: E402


def main(n=20):
    rows = [r for r in memory._rows(memory.CONV) if (r.get("zh") or r.get("en"))]
    if not rows:
        print("no rows to test")
        return
    random.seed(7)
    sample = random.sample(rows, min(n, len(rows)))
    ok = 0
    for r in sample:
        text = (r.get("zh") or r.get("en") or "")
        q = text[:8] if len(text) >= 8 else text
        res = memory.search(q, limit=5)
        found = any(f.get("said", "") and text[:20] in f.get("said", "") for f in res.get("found", []))
        ok += 1 if found else 0
    print(f"recall@5 = {ok}/{len(sample)}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 20)
