"""Alat bantu sesi "Buka Kantor Klip" (dijalankan Claude, bukan Colab).

  python kantor/buka_kantor.py mulai          -> tandai Bayu & Sinta bekerja, cetak VOD yang belum punya paket
  python kantor/buka_kantor.py simpan F.json  -> gabungkan paket judul/caption/hashtag ke antrean.json,
                                                tulis PAKET.md, dan perbarui laporan.json

Format F.json:
{
  "_ringkasan": "satu kalimat rencana hari ini",
  "<id video>": {
    "rasa": "lucu | kaget | rage | wholesome",
    "fokus": "momen yang dicari Klipku, misal: momen kaget dan teriak",
    "judul": ["opsi 1", "opsi 2", "opsi 3"],
    "caption": "caption pendek bahasa Indonesia",
    "hashtag": ["#windah", "#gta6"]
  }
}
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANTREAN = ROOT / "antrean.json"
LAPORAN = ROOT / "laporan.json"
PAKET_MD = ROOT / "PAKET.md"
RASA = {"lucu": "😂", "kaget": "😱", "rage": "🔥", "wholesome": "🥹"}


def iso(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t or time.time()))


def load(p, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def save(p, d):
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def set_lap(agen, **isi):
    lap = load(LAPORAN, {})
    cur = lap.get(agen) or {}
    for k, v in isi.items():
        if v is None:
            cur.pop(k, None)
        else:
            cur[k] = v
    cur["diperbarui"] = iso()
    lap[agen] = cur
    save(LAPORAN, lap)


def mulai():
    sampai = iso(time.time() + 25 * 60)
    set_lap("pantau", status={"aktivitas": "kerja", "label": "membuka kantor, cek antrean…", "sampai": sampai})
    set_lap("subindo", status={"aktivitas": "kerja", "label": "menyiapkan judul & hashtag…", "sampai": sampai})
    data = load(ANTREAN, {"antrean": []})
    perlu = [{"id": x["id"], "streamer": x.get("streamer"), "judul_asli": x.get("judul"), "url": x.get("url"),
              "prioritas": bool(x.get("prioritas"))}
             for x in data.get("antrean", []) if x.get("status") == "baru" and not x.get("paket")]
    perlu.sort(key=lambda x: not x["prioritas"])  # VOD prioritas dikerjakan duluan
    print(json.dumps({"perlu_paket": perlu, "total_antrean_baru":
                      sum(1 for x in data.get("antrean", []) if x.get("status") == "baru")}, ensure_ascii=False, indent=2))


def simpan(path):
    paket = load(Path(path), {})
    ringkasan = paket.pop("_ringkasan", None)
    data = load(ANTREAN, {"antrean": []})
    n = 0
    for x in data.get("antrean", []):
        p = paket.get(x.get("id"))
        if isinstance(p, dict):
            x["paket"] = {k: p[k] for k in ("rasa", "fokus", "judul", "caption", "hashtag") if k in p}
            n += 1
    save(ANTREAN, data)

    # PAKET.md: mudah dibaca & disalin dari iPad
    rows = ["# Paket upload\n", f"_Diperbarui {time.strftime('%d-%m-%Y %H:%M', time.gmtime(time.time() + 7 * 3600))} WIB_\n"]
    if ringkasan:
        rows.append(f"**Rencana:** {ringkasan}\n")
    for x in data.get("antrean", []):
        p = x.get("paket")
        if not p:
            continue
        rows.append(f"\n## {RASA.get(p.get('rasa', ''), '🎬')} {x.get('streamer', '')}: {x.get('judul', '')}\n")
        rows.append(f"Status: **{x.get('status')}** · [video asli]({x.get('url')})\n")
        if p.get("fokus"):
            rows.append(f"\nFokus momen: {p['fokus']}\n")
        for j in p.get("judul", []):
            rows.append(f"- {j}")
        if p.get("caption"):
            rows.append(f"\nCaption:\n```\n{p['caption']}\n{' '.join(p.get('hashtag', []))}\n```")
    PAKET_MD.write_text("\n".join(rows) + "\n", encoding="utf-8")

    tunggu = sum(1 for x in data.get("antrean", []) if x.get("status") == "baru")
    set_lap("pantau", status=None)
    set_lap("subindo", status=None,
            ringkasan=ringkasan or f"Paket judul & hashtag untuk {n} VOD siap.",
            angka=[{"label": "Paket siap", "nilai": f"{n} VOD"}],
            menunggu=([f"{tunggu} VOD siap dipotong: buka Colab → Kerjakan antrean"] if tunggu else None))
    print(f"{n} paket disimpan. PAKET.md diperbarui.")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "mulai":
        mulai()
    elif len(sys.argv) >= 3 and sys.argv[1] == "simpan":
        simpan(sys.argv[2])
    else:
        sys.exit(__doc__)
