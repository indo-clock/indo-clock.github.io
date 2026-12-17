#!/usr/bin/env python3
"""Daily update of the hand-checked warning signals, read from public news feeds.

Free, no API key. Reads Google News RSS searches and publisher RSS feeds (titles and lead
paragraphs), pulls the latest figure for each signal with simple patterns, checks it is in a
plausible range, and stores it in live.json under "signals" with the date, headline and link,
so every number on the page can be traced to its source. If nothing new is found, the previous
value is kept with its original date. Standard library only.
"""
import json, re, datetime as dt, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "live.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; doomsday-clock-bot/1.0)"}
TODAY = dt.date.today()

def gnews(q, lang="id", days=30):
    p = {"q": f"{q} when:{days}d", "hl": "id" if lang == "id" else "en-US", "gl": "ID" if lang == "id" else "US",
         "ceid": "ID:id" if lang == "id" else "US:en"}
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(p)

PUBLISHER = ["https://www.antaranews.com/rss/ekonomi.xml", "https://www.cnbcindonesia.com/news/rss",
             "https://www.cnbcindonesia.com/market/rss"]

def items(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            root = ET.fromstring(r.read())
    except Exception as e:
        print("feed failed:", url[:90], e); return []
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        desc = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", it.findtext("description") or "")).strip()
        src = it.find("source"); outlet = (src.text or "").strip() if src is not None else ""
        if " - " in title and (not outlet or title.endswith(" - " + outlet)):
            title, o = title.rsplit(" - ", 1); outlet = outlet or o
        try: date = parsedate_to_datetime(it.findtext("pubDate")).date()
        except Exception: date = TODAY
        out.append({"title": title, "text": (title + ". " + desc).lower(), "url": (it.findtext("link") or "").strip(),
                    "outlet": outlet or urllib.parse.urlparse(url).netloc.replace("www.", ""), "date": date})
    return out

def num(s): return float(s.replace(",", "."))

# Numeric signals: search queries, pattern, plausible range, optional extra condition.
NUMERIC = {
 "Foreign-exchange reserves": dict(q=["cadangan devisa bulan impor"], rx=r"(\d{1,2}[.,]\d)\s*bulan\s+impor", lo=2, hi=15),
 "Inflation (since Prabowo took office)": dict(q=["inflasi tahunan BPS yoy", "inflasi year on year BPS"],
     rx=r"inflasi[^.%]{0,90}?(-?\d{1,2}[.,]\d{1,2})\s*(?:%|persen)", lo=-3, hi=40,
     need=r"tahunan|yoy|year.on.year|\(y-on-y\)", avoid=r"bulanan|month.to.month|mtm|tahun kalender|ytd"),
 "Fiscal deficit": dict(q=["defisit APBN persen PDB"], rx=r"defisit[^.]{0,110}?(\d[.,]\d{1,2})\s*(?:%|persen)\s*(?:dari\s+|terhadap\s+)?(?:pdb|produk domestik)", lo=0, hi=12),
 "Interest bill": dict(q=["bunga utang persen pendapatan negara"], rx=r"bunga utang[^.]{0,110}?(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:%|persen)\s*(?:dari\s+|terhadap\s+)?(?:total\s+)?pendapatan", lo=5, hi=70),
 "Government bond yield (10-year)": dict(q=["yield SBN 10 tahun", "imbal hasil SUN tenor 10 tahun"],
     rx=r"(?:yield|imbal hasil)[^.%]{0,90}?(?:10 tahun|10-year|10y|tenor 10)[^.%]{0,60}?(\d{1,2}[.,]\d{1,3})\s*(?:%|persen)", lo=4, hi=25),
 "Foreign selling of stocks": dict(q=["asing jual bersih sepanjang tahun triliun", "net sell asing sejak awal tahun"],
     rx=r"(?:jual bersih|net sell)[^.]{0,70}?rp\s?(\d{1,3}(?:[.,]\d{1,2})?)\s*(?:t\b|triliun)", lo=0, hi=500,
     need=r"sepanjang|sejak awal tahun|year to date|ytd|tahun berjalan"),
}

def latest_number(spec, pool):
    best = None
    for it in pool:
        t = it["text"]
        if spec.get("need") and not re.search(spec["need"], t): continue
        if spec.get("avoid") and re.search(spec["avoid"], t): continue
        m = re.search(spec["rx"], t)
        if not m: continue
        v = num(m.group(1))
        if re.search(r"(?:hampir|nyaris|nearly|almost|mendekati)\s*(?:rp\s?)?" + re.escape(m.group(1)), t): v = round(v * 0.98, 1)
        if not spec["lo"] <= v <= spec["hi"]: continue
        if best is None or it["date"] > best[1]["date"]: best = (v, it)
    return best

INDO = r"indonesia|\bri\b|republik indonesia|pemerintah ri"
OTHER = r"france|prancis|amgen|china|india|filipina|philippines|thailand|malaysia|vietnam|brazil|turki|turkey"
AG = {"moodys": r"moody", "fitch": r"fitch", "sp": r"s&p|standard (?:&|and) poor"}
def rating_level(t):
    if re.search(r"(?:turun|pangkas|downgrade|memangkas)[^.]{0,70}(?:bb\+|ba1|junk|sampah|non.?investment)", t): return 3
    if re.search(r"(?:turun|pangkas|downgrade|memangkas)[^.]{0,70}(?:bbb-|bbb−|baa3)", t): return 2
    if re.search(r"outlook[^.]{0,40}negati(?:f|ve)|negative outlook|prospek negatif", t): return 1
    if re.search(r"outlook (?:stabil|positif)|stable outlook|positive outlook|(?:pertahankan|afirmasi|affirm)[^.]{0,40}bbb\b", t): return 0
    return None

def main():
    live = json.loads(OUT.read_text()) if OUT.exists() else {}
    sig = live.get("signals", {})
    found = 0
    for name, spec in NUMERIC.items():
        pool = [i for q in spec["q"] for i in items(gnews(q, days=45))]
        r = latest_number(spec, pool)
        if r and (name not in sig or r[1]["date"].isoformat() >= sig[name].get("date", "")):
            v, it = r
            sig[name] = {"now": v, "date": it["date"].isoformat(), "headline": it["title"][:200], "url": it["url"][:500], "outlet": it["outlet"][:60]}
            found += 1
    # Sovereign rating: latest stance of each agency; the worst one counts.
    SEED = {"moodys": {"lvl": 1, "date": "2026-02-05"}, "fitch": {"lvl": 1, "date": "2026-03-03"}, "sp": {"lvl": 0, "date": "2026-07-13"}}
    ag = live.get("agencies", dict(SEED))
    for a in SEED:  # drop any stored entry that is not about Indonesia
        if a not in ag or (ag[a].get("headline") and not re.search(INDO, ag[a]["headline"].lower())):
            ag[a] = dict(SEED[a])
    for it in items(gnews("Indonesia peringkat utang Moody's OR Fitch OR \"S&P\"", days=30)) + items(gnews("Indonesia sovereign rating Moody's OR Fitch OR S&P", "en", 30)):
        if not re.search(INDO, it["title"].lower()) or re.search(OTHER, it["title"].lower()): continue
        lvl = rating_level(it["text"])
        if lvl is None: continue
        for a, rx in AG.items():
            if re.search(rx, it["text"]) and it["date"].isoformat() >= ag[a]["date"]:
                ag[a] = {"lvl": lvl, "date": it["date"].isoformat(), "headline": it["title"][:200], "url": it["url"][:500], "outlet": it["outlet"][:60]}
    live["agencies"] = ag
    worst = max(ag.values(), key=lambda x: (x["lvl"], x["date"]))
    sig["Sovereign rating"] = {"level": worst["lvl"], "date": worst["date"], "headline": worst.get("headline", ""), "url": worst.get("url", ""), "outlet": worst.get("outlet", "")}
    # Event signals: look at the last few weeks of news.
    def scan(queries, days, rules, name):
        pool = [i for q in queries for i in items(gnews(q, days=days))]
        if not pool and name in sig:  # feeds unreachable: keep the last reading
            return
        lvl, top = 0, None
        for it in pool:
            for k, rx in rules:
                if re.search(rx, it["text"]) and (k > lvl or (k == lvl and top and it["date"] > top["date"])):
                    lvl, top = k, it
        sig[name] = {"level": lvl, "date": (top["date"].isoformat() if top else TODAY.isoformat()),
                     "headline": top["title"][:200] if top else "", "url": top["url"][:500] if top else "", "outlet": top["outlet"][:60] if top else ""}
    scan(["demo ricuh", "unjuk rasa serentak", "demo di berbagai daerah"], 14,
         [(1, r"demo|unjuk rasa|aksi massa"), (2, r"(?:demo|unjuk rasa|aksi)[^.]{0,120}(?:ricuh|bentrok|ditangkap|diamankan)|(?:ricuh|bentrok)[^.]{0,120}(?:demo|unjuk rasa)"),
          (3, r"(?:demo|unjuk rasa|aksi)[^.]{0,120}(?:serentak|di berbagai (?:daerah|kota)|puluhan kota|seluruh indonesia|nasional)")], "Street unrest")
    scan(["burden sharing BI SBN", "BI beli SBN pasar perdana defisit"], 60,
         [(1, r"burden sharing|pasar perdana|monetisasi utang"), (2, r"(?:sepakat|kesepakatan|skb|resmi)[^.]{0,100}(?:burden sharing|pasar perdana)")], "Central bank financing the budget")
    scan(["rush money bank", "pembatasan penarikan dana bank", "kontrol devisa Indonesia"], 30,
         [(1, r"rush money|penarikan dana besar|antre(?:an)? tarik tunai|bank run"), (2, r"pembatasan penarikan|batasi penarikan|limit penarikan"),
          (3, r"kontrol devisa|capital control|pembatasan konversi")], "Capital controls or bank runs")
    live["signals"] = sig
    live["signals_updated"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    OUT.write_text(json.dumps(live, indent=1, ensure_ascii=False))
    print(f"{found} numeric signals refreshed;", json.dumps(sig, ensure_ascii=False)[:1500])

if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never fail the daily job; the page keeps the previous values
        print("signals update skipped:", e)
