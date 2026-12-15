#!/usr/bin/env python3
"""Daily news collector for the Indonesia bankruptcy Doomsday Clock.

Free, no API key: reads public RSS feeds (Google News searches and Antara),
classifies each story by pillar, direction and severity with keyword rules,
and merges the result into news.json, keeping the last 90 days.
Standard library only, so the GitHub Action needs no installs.
"""
import json, re, hashlib, datetime as dt, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "news.json"
KEEP_DAYS, MAX_ITEMS = 90, 300

def gnews(q, lang="id"):
    p = {"q": q + " when:7d", "hl": "id" if lang == "id" else "en-US",
         "gl": "ID" if lang == "id" else "US", "ceid": "ID:id" if lang == "id" else "US:en"}
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(p)

FEEDS = [
    gnews("korupsi kerugian negara"), gnews("KPK tersangka korupsi"), gnews("Kejagung korupsi triliun"),
    gnews("IHSG anjlok OR IHSG melemah OR IHSG menguat"), gnews("rupiah melemah OR rupiah menguat dolar"),
    gnews("defisit APBN utang pemerintah"), gnews("Danantara OR MBG OR \"Koperasi Desa Merah Putih\" anggaran"),
    gnews("demo ricuh OR unjuk rasa mahasiswa"), gnews("Papua KKB OR konflik Papua tewas"),
    gnews("karhutla OR kebakaran hutan hektare"), gnews("deforestasi OR banjir bandang OR longsor tewas"),
    gnews("Indonesia rating outlook Moody's OR Fitch OR S&P", "en"), gnews("Indonesia corruption trillion rupiah", "en"),
    "https://www.antaranews.com/rss/ekonomi.xml",
]

# pillar keywords (Indonesian and English); first match by score wins
PILLAR = {
    "eco": r"karhutla|kebakaran hutan|kebakaran lahan|gambut|deforestasi|hutan|banjir|longsor|gempa|erupsi|bencana|kabut asap|forest|fire|haze|flood|landslide|deforest|tambang ilegal|pencemaran|satwa",
    "soc": r"demo|unjuk rasa|ricuh|kerusuhan|bentrok|tewas|korban jiwa|papua|kkb|ham|penembakan|ditangkap massal|protest|riot|unrest|clash|killed|human rights|aparat",
    "gov": r"mk |mahkamah|dpr|mpr|kpk dilemahkan|revisi uu|kepercayaan publik|survei kepuasan|wakil presiden|menteri dicopot|reshuffle|rating|outlook|moody|fitch|s&p|tni|dwifungsi|governance|court|parliament",
    "econ": r"korupsi|kerugian negara|suap|gratifikasi|ihsg|saham|bursa|rupiah|dolar|inflasi|apbn|defisit|utang|obligasi|sbn|pajak|danantara|mbg|makan bergizi|koperasi desa|bi rate|suku bunga|investor|asing|ekspor|impor|pdb|pertumbuhan ekonomi|corruption|\bstocks?\b|currency|deficit|debt|inflation|bank indonesia|budget",
}
NEG = r"anjlok|ambrol|ambles|jatuh|terjerembab|tertekan|terkoreksi|koreksi|memburuk|net sell|merosot|melemah|turun tajam|terjun|rontok|ambruk|defisit melebar|krisis|korupsi|kerugian negara|tersangka|suap|ricuh|tewas|kerusuhan|bentrok|darurat|banjir|longsor|kebakaran|karhutla|deforestasi|negatif|downgrade|dipangkas|gagal|mangkrak|pelanggaran|penembakan|keracunan|phk|outflow|jual bersih|plunge|slump|fall|weak|crisis|corruption|riot|killed|negative|downgrade|default|fire|flood"
POS = r"menguat|\bnaik\b|melonjak|rebound|surplus|tumbuh|membaik|stabil|positif|upgrade|beli bersih|inflow|ditangkap.*koruptor|vonis|dihukum|uang negara kembali|pemulihan|strengthen|\brises?\b|rally|upgrade|growth|improve|recover"
SEV3 = r"triliun|terbesar|rekor|terendah|tertinggi sepanjang|trading halt|darurat|puluhan tewas|ratusan|juta hektare|record|biggest|worst|halt|dozens killed"
SEV2 = r"miliar|tajam|signifikan|tewas|ribuan|hektare|sharp|billion|killed"

def classify(text):
    t = text.lower()
    scores = {p: len(re.findall(rx, t)) for p, rx in PILLAR.items()}
    pillar = max(scores, key=scores.get)
    if scores[pillar] == 0:
        return None
    neg, pos = len(re.findall(NEG, t)), len(re.findall(POS, t))
    if neg == pos == 0:
        return None
    d = 1 if neg >= pos else -1
    sev = 3 if re.search(SEV3, t) else 2 if re.search(SEV2, t) else 1
    return pillar, d, sev

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (news-collector)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def parse(xml):
    root = ET.fromstring(xml)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")
        src = it.find("source")
        outlet = (src.text if src is not None and src.text else "").strip()
        if not outlet and " - " in title:
            title, outlet = title.rsplit(" - ", 1)
        elif outlet and title.endswith(" - " + outlet):
            title = title[: -len(outlet) - 3]
        try:
            date = parsedate_to_datetime(it.findtext("pubDate")).date().isoformat()
        except Exception:
            date = dt.date.today().isoformat()
        yield title, link, outlet or "Antara", date, desc

def main():
    old = []
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8")).get("items", [])
        except Exception:
            old = []
    seen = {i.get("id") for i in old}
    new = []
    for url in FEEDS:
        try:
            for title, link, outlet, date, desc in parse(fetch(url)):
                if not link.startswith("https://") or not title:
                    continue
                c = classify(title + " " + desc)
                if not c:
                    continue
                key = re.sub(r"\W+", "", title.lower())[:120]
                i = "n" + hashlib.sha1(key.encode()).hexdigest()[:12]
                if i in seen:
                    continue
                seen.add(i)
                p, d, s = c
                new.append({"id": i, "date": date, "headline": title[:240], "outlet": outlet[:80], "url": link[:500],
                            "pillar": p, "dir": d, "sev": s, "summary": re.sub(r"\s+", " ", desc).strip()[:300],
                            "via": "RSS keyword rules"})
        except Exception as e:  # one broken feed must not stop the run
            print("feed failed:", url[:80], e)
    cutoff = (dt.date.today() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    items = [i for i in old + new if i.get("date", "") >= cutoff]
    items.sort(key=lambda i: i.get("date", ""), reverse=True)
    items = items[:MAX_ITEMS]
    OUT.write_text(json.dumps({"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
                               "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(new)} new stories, {len(items)} kept")

if __name__ == "__main__":
    main()
