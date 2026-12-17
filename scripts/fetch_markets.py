#!/usr/bin/env python3
"""Daily market update for the warning-signal cards (free sources, no API key).

Writes live.json with:
  - rupiah per US dollar (ECB reference rate via Frankfurter; fallback open.er-api.com)
  - IHSG (Jakarta Composite) last close and fall from its all-time peak (Yahoo Finance chart; fallback Stooq)
If a source fails, the previous value in live.json is kept, so the page never goes blank.
Standard library only.
"""
import json, csv, io, datetime as dt, urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "live.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; doomsday-clock-bot/1.0)"}
IHSG_PEAK_SEED = 8647.0   # all-time closing high before the 2026 fall
FX_HIGH_SEED = 18447.0    # record weak rupiah before this job started

def get(url, timeout=25):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")

def rupiah():
    try:
        j = json.loads(get("https://api.frankfurter.app/latest?from=USD&to=IDR"))
        return float(j["rates"]["IDR"]), j.get("date"), "ECB reference rate (Frankfurter)"
    except Exception as e:
        print("frankfurter failed:", e)
    j = json.loads(get("https://open.er-api.com/v6/latest/USD"))
    return float(j["rates"]["IDR"]), dt.datetime.fromtimestamp(j["time_last_update_unix"], dt.timezone.utc).date().isoformat(), "open.er-api.com"

def ihsg():
    for host in ("query1", "query2"):
        try:
            j = json.loads(get(f"https://{host}.finance.yahoo.com/v8/finance/chart/%5EJKSE?range=5y&interval=1d"))
            r = j["chart"]["result"][0]
            pts = [(t, c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c]
            t, last = pts[-1]
            return float(last), max(c for _, c in pts), dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat(), "Yahoo Finance"
        except Exception as e:
            print(host, "failed:", e)
    rows = list(csv.DictReader(io.StringIO(get("https://stooq.com/q/d/l/?s=%5Ejkse&i=d"))))
    rows = [r for r in rows if r.get("Close") not in (None, "", "N/D")]
    closes = [float(r["Close"]) for r in rows]
    return closes[-1], max(closes[-1300:]), rows[-1]["Date"], "Stooq"

def main():
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    out = dict(old)
    try:
        v, d, src = rupiah()
        hi = max(v, float(old.get("fx", {}).get("high", FX_HIGH_SEED)))
        out["fx"] = {"value": round(v, 1), "date": d, "high": round(hi, 1), "source": src}
    except Exception as e:
        print("rupiah: keeping previous value:", e)
    try:
        last, mx, d, src = ihsg()
        peak = max(IHSG_PEAK_SEED, mx, float(old.get("ihsg", {}).get("peak", 0)))
        out["ihsg"] = {"value": round(last, 2), "peak": round(peak, 2), "fall": round((1 - last / peak) * 100, 1), "date": d, "source": src}
    except Exception as e:
        print("IHSG: keeping previous value:", e)
    out["updated"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps(out))

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("market update skipped:", e)
