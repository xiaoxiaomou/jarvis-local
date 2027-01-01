"""Network and market helpers: ping / speed test, exchange rates, fund quotes."""
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
SPEED_URLS = ["https://mirrors.cloud.tencent.com/ubuntu/ls-lR.gz", "https://mirrors.aliyun.com/ubuntu/ls-lR.gz"]


def ping(host="www.baidu.com", count=4):
    h = (host or "").strip() or "www.baidu.com"
    h = re.sub(r"^https?://", "", h).split("/")[0]
    try:
        p = subprocess.run(["ping", "-n", str(max(1, min(int(count or 4), 8))), h], capture_output=True, timeout=30)
        out = p.stdout.decode("gbk", "replace")
    except Exception as e:
        return {"ok": False, "error": str(e)}
    rtts = [int(x) for x in re.findall(r"(?:time|时间)\s*[=<]\s*(\d+)\s*ms", out)]
    loss = re.search(r"(\d+)%", out)
    res = {"ok": True, "host": h, "reply_ms": rtts, "loss_pct": int(loss.group(1)) if loss else None}
    if rtts:
        res["avg_ms"] = round(sum(rtts) / len(rtts), 1)
        res["min_ms"] = min(rtts)
        res["max_ms"] = max(rtts)
    return res


def speed_test(mb=4):
    n = int(max(1, min(int(mb or 4), 12))) * 1048576
    for url in SPEED_URLS:
        try:
            req = urllib.request.Request(url, headers={**UA, "Range": f"bytes=0-{n - 1}"})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read(n)
            dt = time.time() - t0
            if dt > 0 and data:
                return {"ok": True, "mbps_download": round(len(data) / 1048576 / dt, 2),
                        "mb": round(len(data) / 1048576, 2), "seconds": round(dt, 2), "source": url.split("/")[2]}
        except Exception:
            continue
    return {"ok": False, "error": "all speed-test sources failed"}


def net_diag(action="ping", host="", mb=4):
    if (action or "ping").lower() == "speed":
        return speed_test(mb)
    return ping(host)


def fx_rate(base="USD", quote="CNY", amount=1):
    b, q = (base or "USD").upper(), (quote or "CNY").upper()
    try:
        d = json.loads(urllib.request.urlopen(urllib.request.Request(
            "https://api.frankfurter.app/latest?" + urllib.parse.urlencode({"from": b, "to": q}), headers=UA),
            timeout=15).read())
        rates = d.get("rates") or {}
        if q not in rates:
            return {"ok": False, "error": f"no rate for {b}->{q}"}
        r = rates[q]
        return {"ok": True, "from": b, "to": q, "rate": r, "amount": amount,
                "result": round(float(amount or 1) * r, 4), "date": d.get("date")}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


def fund_quote(code=""):
    c = re.sub(r"\D", "", str(code or ""))
    if len(c) != 6:
        return {"ok": False, "error": "give a 6-digit fund code (e.g. 000001, 161725)"}
    try:
        raw = urllib.request.urlopen(urllib.request.Request(f"https://qt.gtimg.cn/q=jj{c}", headers=UA), timeout=15).read().decode("gbk", "replace")
        f = raw.split('="')[1].split('"')[0].split("~")
        if len(f) < 9:
            return {"ok": False, "error": f"no fund quote for {code}"}
        return {"ok": True, "code": f[0], "name": f[1], "nav": f[5], "accumulated_nav": f[6],
                "change_pct": f[7], "date": f[8]}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


TOOLS = [
    {"type": "function", "function": {
        "name": "net_diag",
        "description": "Network diagnostics: action='ping' with host (e.g. baidu.com) returns latency/loss; "
                       "action='speed' runs a download speed test (MB/s).",
        "parameters": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["ping", "speed"]}, "host": {"type": "string"}, "mb": {"type": "integer"}}}}},
    {"type": "function", "function": {
        "name": "fx_rate",
        "description": "Currency exchange rate (e.g. USD to CNY) and converted amount.",
        "parameters": {"type": "object", "properties": {
            "base": {"type": "string"}, "quote": {"type": "string"}, "amount": {"type": "number"}}}}},
    {"type": "function", "function": {
        "name": "fund_quote",
        "description": "Chinese mutual fund quote (net value, daily change %) by 6-digit code.",
        "parameters": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}}},
]
FNS = {"net_diag": net_diag, "fx_rate": fx_rate, "fund_quote": fund_quote}
HINT = " For 网速/延迟 use net_diag; 汇率 use fx_rate; 基金净值 use fund_quote."


def provide():
    return [(t, FNS[t["function"]["name"]]) for t in TOOLS], HINT
