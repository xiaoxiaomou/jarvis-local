"""实体关系图谱 (lightweight 骨架): people, organisations, projects and events with the links between them."""
import json
import time

from ..paths import DATA

GRAPH = DATA / "graph.json"


def _load():
    try:
        return json.loads(GRAPH.read_text(encoding="utf-8"))
    except Exception:
        return {"nodes": {}, "edges": []}


def _save(d):
    DATA.mkdir(parents=True, exist_ok=True)
    GRAPH.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def graph(action="query", name="", relation="", target="", note=""):
    """Remember and look up who/what relates to whom: graph_add('张三', '同事', '某某公司')."""
    a = (action or "query").strip().lower()
    g = _load()
    if a == "add":
        if not name.strip():
            return {"ok": False, "error": "give a name"}
        g["nodes"].setdefault(name, {"note": "", "at": time.strftime("%Y-%m-%d %H:%M")})
        if note:
            g["nodes"][name]["note"] = note
        if relation and target:
            key = (name, relation, target)
            if not any((e["from"], e["rel"], e["to"]) == key for e in g["edges"]):
                g["edges"].append({"from": name, "rel": relation, "to": target,
                                   "at": time.strftime("%Y-%m-%d %H:%M")})
                g["nodes"].setdefault(target, {"note": "", "at": time.strftime("%Y-%m-%d %H:%M")})
        _save(g)
        return {"ok": True, "name": name, "edges": len(g["edges"])}
    if a == "query":
        n = name.strip()
        if not n:
            return {"ok": True, "nodes": [{"name": k, **v} for k, v in g["nodes"].items()][:50]}
        out = [e for e in g["edges"] if n in (e["from"], e["to"])]
        return {"ok": True, "name": n, "node": g["nodes"].get(n), "edges": out[:30]}
    if a == "forget":
        g["nodes"].pop(name, None)
        g["edges"] = [e for e in g["edges"] if name not in (e["from"], e["to"])]
        _save(g)
        return {"ok": True}
    return {"ok": False, "error": "action must be add / query / forget"}


TOOLS = [
    {"type": "function", "function": {
        "name": "graph",
        "description": "人/组织/项目的实体关系图谱：action=add (name, relation, target, note 可选) 记一条关系，"
                       "query (name 或空=全部) 查询，forget (name) 删除。",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["add", "query", "forget"]},
            "name": {"type": "string"}, "relation": {"type": "string"},
            "target": {"type": "string"}, "note": {"type": "string"}}, "required": ["action"]}}},
]
FNS = {"graph": graph}
HINT = " 人物/组织/项目关系 use graph."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
