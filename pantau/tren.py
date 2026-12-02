"""Agen Pencari Tren (Rani): radar harian video Trending YouTube Indonesia.

Jalan di GitHub Actions tiap hari. Pakai YouTube Data API (videos.list chart=mostPopular,
1 unit kuota per panggilan) dengan API key biasa di secret YT_API_KEY.
Menulis tren.json (detail) dan laporan Rani di laporan.json.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STREAMER = ROOT / "streamer.json"
LAPORAN = ROOT / "laporan.json"
TREN = ROOT / "tren.json"
KEY = os.environ.get("YT_API_KEY", "").strip()
KATEGORI = {"20": "Gaming", "24": "Hiburan", "23": "Komedi", "22": "Vlog"}
STOP = set("""yang dan di ke dari ini itu aku kamu kita ini ada untuk dengan the a of to in is on
for my me i you we it this that at be vs ft feat part episode eps live full official video
gameplay indonesia indo new baru jadi sama lagi gak ga bisa apa kok sih nih dong udah sudah""".split())


def load(p, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def save(p, d):
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def api(path, **q):
    q["key"] = KEY
    url = f"https://www.googleapis.com/youtube/v3/{path}?{urllib.parse.urlencode(q)}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


# Rani boleh menambah streamer sendiri (izin pengguna), dengan saringan pengaman.
BLOK = re.compile(r"esport|official|resmi|\btv\b|clip|klip|highlight|news|berita|music|musik|kids|anak|upin|ipin|cartoon|kartun|trailer", re.I)
MAKS_PER_HARI = 2
MAKS_TOTAL_OTOMATIS = 15


def tambah_otomatis(calon, now):
    daftar = load(STREAMER, [])
    otomatis = [s for s in daftar if s.get("sumber") == "rani"]
    ditambah = []
    for c in calon:
        if len(ditambah) >= MAKS_PER_HARI or len(otomatis) + len(ditambah) >= MAKS_TOTAL_OTOMATIS:
            break
        if BLOK.search(c["nama"]) or BLOK.search(c.get("contoh", "")):
            continue
        if not (c["jumlah"] >= 2 or c.get("ada_live")):
            continue
        bahasa = c.get("bahasa")
        if bahasa not in ("id", "en", ""):
            continue  # selain Indonesia/Inggris tidak cocok untuk channel sub Indo
        fmt = "gaming916" if c.get("kategori") == "Gaming" else "face916"  # layar penuh, bukan latar blur
        daftar.append({"nama": c["nama"], "channel_id": c["channel_id"], "format": fmt,
                       **({"bahasa": bahasa} if bahasa else {}), "sumber": "rani",
                       "ditambahkan": now.strftime("%Y-%m-%d")})
        ditambah.append(c["nama"])
    if ditambah:
        save(STREAMER, daftar)
    return ditambah


def main():
    now = datetime.now(timezone.utc)
    lap = load(LAPORAN, {})
    if not KEY:
        lap["tren"] = {"ringkasan": "Belum bisa kerja: API key YouTube belum dipasang.",
                       "mendesak": ["Pasang secret YT_API_KEY di GitHub (lihat README)"], "diperbarui": iso(now)}
        save(LAPORAN, lap)
        print("YT_API_KEY kosong", file=sys.stderr)
        return

    dipantau = {s.get("channel_id") for s in load(STREAMER, []) if s.get("channel_id")}
    dipantau |= {c.get("channel_id") for c in load(ROOT / "abaikan.json", {}).get("channel", []) if c.get("channel_id")}
    videos = []
    for cat, nama in KATEGORI.items():
        try:
            d = api("videos", part="snippet,statistics", chart="mostPopular", regionCode="ID",
                    videoCategoryId=cat, maxResults=50)
        except Exception as e:  # noqa: BLE001  kategori tertentu bisa tidak tersedia
            print(f"kategori {nama}: {e}", file=sys.stderr)
            continue
        for v in d.get("items", []):
            sn = v["snippet"]
            videos.append({"id": v["id"], "judul": sn.get("title", ""), "channel": sn.get("channelTitle", ""),
                           "channel_id": sn.get("channelId"), "kategori": nama,
                           "live": sn.get("liveBroadcastContent") != "none" or "live" in sn.get("title", "").lower(),
                           "bahasa": (sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "")[:2].lower(),
                           "views": int(v.get("statistics", {}).get("viewCount", 0))})

    # channel yang sering trending tapi belum dipantau
    per_ch = {}
    for v in videos:
        c = per_ch.setdefault(v["channel_id"], {"nama": v["channel"], "channel_id": v["channel_id"],
                                                "jumlah": 0, "views": 0, "kategori": Counter(), "contoh": v["judul"]})
        c["jumlah"] += 1
        c["streamer"] = c.get("streamer", False) or v["kategori"] == "Gaming" or v["live"]
        c["ada_live"] = c.get("ada_live", False) or v["live"]
        c["bahasa"] = c.get("bahasa") or v["bahasa"]
        c["views"] += v["views"]
        c["kategori"][v["kategori"]] += 1
    belum = [c for cid, c in per_ch.items() if cid not in dipantau]
    for c in belum:
        c["kategori"] = c["kategori"].most_common(1)[0][0]
    urut = lambda xs: sorted(xs, key=lambda c: (c["jumlah"], c["views"]), reverse=True)
    # calon streamer: channel gaming atau yang videonya live; kreator hiburan lain dicatat terpisah
    calon = urut([c for c in belum if c["streamer"]])[:8]
    lainnya = urut([c for c in belum if not c["streamer"]])[:8]

    # kata/topik yang sering muncul di judul gaming
    kata = Counter()
    for v in videos:
        if v["kategori"] != "Gaming":
            continue
        for w in set(re.findall(r"[a-z0-9]+(?:\s(?:[ivx]{1,3}|\d{1,2})\b)?", v["judul"].lower())):
            w = w.strip()
            if len(w) > 2 and w.split()[0] not in STOP:
                kata[w] += 1
    topik = [w for w, n in kata.most_common(12) if n >= 2][:6]

    ditambah = tambah_otomatis(calon, now)

    tren = {"diperbarui": iso(now), "calon_streamer": calon, "kreator_hiburan_trending": lainnya, "topik_gaming": topik,
            "jumlah_video": len(videos),
            "teratas": sorted(videos, key=lambda v: v["views"], reverse=True)[:10]}
    save(TREN, tren)

    p = {
        "status": {"aktivitas": "kerja", "label": "scan trending YouTube…", "sampai": iso(now + timedelta(minutes=12))},
        "ringkasan": (f"Topik gaming trending: {', '.join(topik[:4])}." if topik else f"Scan {len(videos)} video trending."),
        "diperbarui": iso(now),
        "angka": [{"label": "Calon streamer", "nilai": f"{len(calon)} channel"}],
    }
    if ditambah:
        p["menunggu"] = [f"Ditambahkan ke Bayu: {', '.join(ditambah)} (cek klipnya di YouTube Studio)"]
        p["ringkasan"] += f" {len(ditambah)} streamer baru masuk pantauan."
    lap["tren"] = p
    save(LAPORAN, lap)
    print(p["ringkasan"])
    for c in calon:
        print(f"  calon: {c['nama']} ({c['jumlah']}x, {c['kategori']})  https://www.youtube.com/channel/{c['channel_id']}")


if __name__ == "__main__":
    main()
