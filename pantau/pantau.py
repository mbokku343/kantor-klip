"""Agen Pemantau (Bayu): cek video baru dari daftar streamer lewat RSS YouTube.

Jalan otomatis di GitHub Actions tiap jam. Tidak download video, hanya membaca RSS,
lalu menambahkan VOD baru ke antrean.json dan menulis laporan Bayu di laporan.json.
Hanya pakai pustaka standar Python.
"""
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STREAMER = ROOT / "streamer.json"
ANTREAN = ROOT / "antrean.json"
LAPORAN = ROOT / "laporan.json"

UA = "Mozilla/5.0 (KantorKlip pemantau)"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}
BARU_JAM = 48          # video lebih tua dari ini diabaikan saat pertama kali melihat channel
MAKS_ANTREAN = 40      # antrean dibatasi supaya tidak menumpuk
MAKS_TERLIHAT = 400


def now():
    return datetime.now(timezone.utc)


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def channel_id(s):
    if s.get("channel_id"):
        return s["channel_id"]
    handle = (s.get("handle") or "").lstrip("@")
    if not handle:
        return None
    html = get(f"https://www.youtube.com/@{handle}")
    m = (re.search(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', html)
         or re.search(r'"externalId":"(UC[\w-]{22})"', html)
         or re.search(r'"channelId":"(UC[\w-]{22})"', html))
    return m.group(1) if m else None


def feed(cid):
    root = ET.fromstring(get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"))
    out = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", namespaces=NS)
        link = e.find("a:link", NS)
        href = link.get("href") if link is not None else f"https://www.youtube.com/watch?v={vid}"
        out.append({
            "id": vid,
            "judul": e.findtext("a:title", namespaces=NS) or "",
            "url": href,
            "terbit": e.findtext("a:published", namespaces=NS) or "",
        })
    return out


def cocok(judul, s):
    kata = [k.lower() for k in s.get("kata_kunci") or []]
    return not kata or any(k in judul.lower() for k in kata)


def cocok_kata(judul, kata):
    """'gta' juga cocok dengan 'GTA VI' / 'GTA 6'; beberapa kata dipisah koma = salah satu."""
    j = judul.lower()
    return any(k.strip().lower() in j for k in kata.split(",") if k.strip())


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--prioritas", default="", help="nama streamer yang diprioritaskan (sebagian nama juga boleh)")
    ap.add_argument("--kata", default="", help="kata kunci judul, mis. 'gta 6,gta vi'")
    opt = ap.parse_args()
    streamers = load(STREAMER, [])
    data = load(ANTREAN, {"antrean": [], "terlihat": {}})
    data.setdefault("antrean", [])
    data.setdefault("terlihat", {})
    batas = now() - timedelta(hours=BARU_JAM)
    baru, gagal, berubah = [], [], False

    for s in streamers:
        nama = s.get("nama") or s.get("handle")
        if s.get("aktif") is False:
            continue
        try:
            cid = channel_id(s)
            if not cid:
                gagal.append(f"{nama}: channel tidak ditemukan")
                continue
            if s.get("channel_id") != cid:
                s["channel_id"] = cid
                berubah = True
            prio = bool(opt.prioritas) and opt.prioritas.lower() in nama.lower()
            for v in feed(cid):
                if prio and v["id"] and "/shorts/" not in v["url"] and cocok_kata(v["judul"], opt.kata or v["judul"]):
                    lama = next((x for x in data["antrean"] if x.get("id") == v["id"]), None)
                    if lama is None or lama.get("status") in ("gagal",):
                        if lama is not None:
                            data["antrean"].remove(lama)
                        item = {"id": v["id"], "streamer": nama, "judul": v["judul"], "url": v["url"],
                                "format": s.get("format", "face916"), "bahasa": s.get("bahasa"), "terbit": v["terbit"],
                                "ditemukan": iso(now()), "status": "baru", "prioritas": True}
                        data["antrean"].append(item)
                        baru.append(item)
                    elif lama.get("status") == "baru":
                        lama["prioritas"] = True
                        baru.append(lama)
                    data["terlihat"][v["id"]] = v["terbit"] or iso(now())
                    continue
                if not v["id"] or v["id"] in data["terlihat"]:
                    continue
                data["terlihat"][v["id"]] = v["terbit"] or iso(now())
                if "/shorts/" in v["url"]:
                    continue
                try:
                    terbit = datetime.fromisoformat(v["terbit"].replace("Z", "+00:00"))
                except ValueError:
                    terbit = now()
                if terbit < batas or not cocok(v["judul"], s):
                    continue
                item = {"id": v["id"], "streamer": nama, "judul": v["judul"], "url": v["url"],
                        "format": s.get("format", "face916"), "bahasa": s.get("bahasa"), "terbit": v["terbit"],
                        "ditemukan": iso(now()), "status": "baru"}
                if s.get("prioritas"):
                    item["prioritas"] = True  # streamer utama: selalu dikerjakan duluan
                data["antrean"].append(item)
                baru.append(item)
        except Exception as e:  # noqa: BLE001  satu channel gagal tidak menghentikan yang lain
            gagal.append(f"{nama}: {str(e)[:120]}")

    # rapikan: yang selesai/gagal disimpan 20 terakhir, antrean baru maksimal MAKS_ANTREAN
    semua_baru = [x for x in data["antrean"] if x.get("status") == "baru"]
    prio = sorted([x for x in semua_baru if x.get("prioritas")], key=lambda x: x.get("terbit") or "")
    biasa = sorted([x for x in semua_baru if not x.get("prioritas")],
                   key=lambda x: x.get("terbit") or "")[-max(0, MAKS_ANTREAN - len(prio)):]  # yang paling baru terbit
    tunggu = biasa + prio  # urutan file; Klara memilih prioritas lebih dulu
    lain = [x for x in data["antrean"] if x.get("status") != "baru"][-20:]
    data["antrean"] = lain + tunggu
    if len(data["terlihat"]) > MAKS_TERLIHAT:
        data["terlihat"] = dict(sorted(data["terlihat"].items(), key=lambda kv: kv[1])[-MAKS_TERLIHAT:])

    save(ANTREAN, data)
    if berubah:
        save(STREAMER, streamers)

    # laporan Bayu
    lap = load(LAPORAN, {})
    t = now()
    n_prio = sum(1 for x in tunggu if x.get("prioritas"))
    if opt.prioritas:
        ringkas = f"Prioritas {opt.prioritas} ({opt.kata or 'semua'}): {n_prio} video siap dipotong duluan."
    elif baru:
        nama_baru = ", ".join(sorted({b["streamer"] for b in baru}))
        ringkas = f"{len(baru)} VOD baru dari {nama_baru}."
    else:
        ringkas = f"Cek {len(streamers)} streamer, belum ada VOD baru."
    p = {
        "status": {"aktivitas": "kerja", "label": "cek VOD streamer…", "sampai": iso(t + timedelta(minutes=12))},
        "ringkasan": ringkas,
        "diperbarui": iso(t),
        "angka": [{"label": "Di antrean", "nilai": f"{len(tunggu)} VOD"}],
    }
    if tunggu:
        p["menunggu"] = [f"{len(tunggu)} VOD menunggu: buka Colab → Kerjakan antrean"]
    if gagal:
        p["mendesak"] = gagal[:3]
    lap["pantau"] = p
    save(LAPORAN, lap)

    print(ringkas)
    for b in baru:
        print(f"  + [{b['streamer']}] {b['judul']}  {b['url']}")
    for g in gagal:
        print(f"  ! {g}", file=sys.stderr)


if __name__ == "__main__":
    main()
