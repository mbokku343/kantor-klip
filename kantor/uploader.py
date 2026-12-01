"""Agen Uploader: upload klip hasil Kantor Klip dari Google Drive ke YouTube sebagai PRIVAT.

Proyek API yang belum diaudit YouTube hanya boleh upload privat, jadi pengguna tinggal
mengubah klip pilihannya ke Publik/Terjadwal di YouTube Studio (sekalian pemeriksaan akhir).

Login pakai alur perangkat (google.com/device), cocok untuk iPad. Token disimpan di Drive.
Butuh env: YT_CLIENT_ID, YT_CLIENT_SECRET (OAuth client jenis "TVs and Limited Input devices").
Opsional: GITHUB_TOKEN + --repo untuk membaca paket (caption/hashtag) dan melapor ke kantor 3D.
"""
import argparse
import base64
import json
import os
import re
import sys
import time
from pathlib import Path

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--folder", required=True, help="folder hasil klip di Drive (KantorKlip)")
ap.add_argument("--repo", default="")
ap.add_argument("--maks", type=int, default=10)
ap.add_argument("--uji", action="store_true", help="cek login & daftar klip saja, tanpa upload")
args = ap.parse_args()

FOLDER = Path(args.folder)
TOKEN_FILE = FOLDER / ".yt_token.json"
CATATAN = FOLDER / ".terupload.json"
CID = os.environ.get("YT_CLIENT_ID", "").strip()
CSECRET = os.environ.get("YT_CLIENT_SECRET", "").strip()
GH = os.environ.get("GITHUB_TOKEN", "").strip()
SCOPE = "https://www.googleapis.com/auth/youtube"
if not (CID and CSECRET):
    sys.exit("YT_CLIENT_ID / YT_CLIENT_SECRET belum ada di Colab Secrets.")


def load(p, d):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def save(p, d):
    Path(p).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- login

def login_perangkat() -> str:
    r = httpx.post("https://oauth2.googleapis.com/device/code", data={"client_id": CID, "scope": SCOPE}, timeout=30)
    if r.status_code != 200:
        sys.exit(f"Gagal minta kode login: {r.text[:300]}")
    d = r.json()
    print("=" * 60)
    print("LOGIN YOUTUBE (sekali saja)")
    print(f"1. Buka tab baru: {d['verification_url']}")
    print(f"2. Masukkan kode:  {d['user_code']}")
    print("3. Pilih akun Google pemilik CHANNEL KLIP, lalu izinkan.")
    print("   Kalau muncul 'Google belum memverifikasi aplikasi ini': Lanjutan → Buka kantor-klip.")
    print("=" * 60)
    batas = time.time() + d.get("expires_in", 900)
    jeda = d.get("interval", 5)
    while time.time() < batas:
        time.sleep(jeda)
        t = httpx.post("https://oauth2.googleapis.com/token", timeout=30, data={
            "client_id": CID, "client_secret": CSECRET, "device_code": d["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}).json()
        if "access_token" in t:
            save(TOKEN_FILE, {"refresh_token": t.get("refresh_token")})
            print("✅ Login berhasil, token disimpan di Drive.")
            return t["access_token"]
        err = t.get("error")
        if err == "slow_down":
            jeda += 5
        elif err != "authorization_pending":
            sys.exit(f"Login gagal: {t}")
    sys.exit("Waktu login habis. Jalankan ulang sel ini.")


def akses() -> str:
    rt = load(TOKEN_FILE, {}).get("refresh_token")
    if rt:
        t = httpx.post("https://oauth2.googleapis.com/token", timeout=30, data={
            "client_id": CID, "client_secret": CSECRET, "refresh_token": rt, "grant_type": "refresh_token"}).json()
        if "access_token" in t:
            return t["access_token"]
        print("Token lama tidak berlaku lagi, login ulang...")
    return login_perangkat()


# ---------------------------------------------------------------- data dari repo

def gh_baca(path):
    if not (GH and args.repo):
        return None
    try:
        r = httpx.get(f"https://api.github.com/repos/{args.repo}/contents/{path}", timeout=30,
                      headers={"Authorization": f"Bearer {GH}", "Accept": "application/vnd.github+json"})
        r.raise_for_status()
        return json.loads(base64.b64decode(r.json()["content"]).decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def gh_lapor(agen, **isi):
    if not (GH and args.repo):
        return
    url = f"https://api.github.com/repos/{args.repo}/contents/laporan.json"
    h = {"Authorization": f"Bearer {GH}", "Accept": "application/vnd.github+json"}
    for _ in range(4):
        try:
            j = httpx.get(url, headers=h, timeout=30).json()
            d = json.loads(base64.b64decode(j["content"]).decode("utf-8"))
            cur = d.get(agen) or {}
            for k, v in isi.items():
                if v is None:
                    cur.pop(k, None)
                else:
                    cur[k] = v
            cur["diperbarui"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            d[agen] = cur
            body = {"message": f"Laporan {agen} (uploader)", "sha": j["sha"], "content": base64.b64encode(
                (json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode()).decode()}
            if httpx.put(url, headers=h, json=body, timeout=30).status_code in (200, 201):
                return
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2)


def norm(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def cari_vod(folder_name, antrean):
    """Folder Klipku: 'YYYY-MM-DD <judul video 50 huruf> (abcd)'. Cocokkan ke item antrean."""
    m = re.match(r"\d{4}-\d{2}-\d{2} (.*) \([0-9a-f]{4}\)$", folder_name)
    kunci = norm(m.group(1) if m else folder_name)[:30]
    for x in antrean:
        if kunci and norm(x.get("judul"))[:30] == kunci:
            return x
    return None


# ---------------------------------------------------------------- upload

def upload(tok, path: Path, judul, deskripsi, tags, kategori):
    meta = {
        "snippet": {"title": judul[:100], "description": deskripsi[:4900], "tags": tags[:15],
                    "categoryId": kategori, "defaultLanguage": "id"},
        "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
    }
    size = path.stat().st_size
    r = httpx.post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                   headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                            "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
                   json=meta, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    with open(path, "rb") as f:
        u = httpx.put(r.headers["Location"], content=f.read(), timeout=600,
                      headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"})
    if u.status_code not in (200, 201):
        raise RuntimeError(f"HTTP {u.status_code}: {u.text[:300]}")
    return u.json()["id"]


def main():
    tok = akses()
    me = httpx.get("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                   headers={"Authorization": f"Bearer {tok}"}, timeout=30).json()
    items = me.get("items") or []
    if not items:
        sys.exit("Akun ini belum punya channel YouTube. Buat channel dulu di aplikasi YouTube, lalu jalankan ulang.")
    print(f"Channel: {items[0]['snippet']['title']}")

    catatan = load(CATATAN, {})
    klip = sorted([p for p in FOLDER.glob("*/*.mp4")
                   if not p.parent.name.startswith(".") and not p.name.endswith(".part.mp4")],
                  key=lambda p: (p.parent.name, p.name))
    belum = [p for p in klip if str(p.relative_to(FOLDER)) not in catatan]
    print(f"{len(klip)} klip di Drive, {len(belum)} belum diupload.")
    if args.uji or not belum:
        return

    antrean = (gh_baca("antrean.json") or {}).get("antrean", [])
    belum.sort(key=lambda p: not (cari_vod(p.parent.name, antrean) or {}).get("prioritas"))
    gh_lapor("klip", status={"aktivitas": "kerja", "label": "upload ke YouTube…",
                             "sampai": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3600))})
    ok, gagal = 0, 0
    for p in belum[: args.maks]:
        vod = cari_vod(p.parent.name, antrean) or {}
        paket = vod.get("paket") or {}
        judul = re.sub(r"^\d+\s*-\s*", "", p.stem).strip() or "Momen streamer"
        streamer = vod.get("streamer", "")
        tags = [h.lstrip("#") for h in paket.get("hashtag", [])] or [streamer, "shorts", "sub indo"]
        hashtag = " ".join(paket.get("hashtag", [])) or "#shorts #subindo"
        sumber = f"\n\nSumber: {streamer} — {vod['url']}" if vod.get("url") else ""
        deskripsi = (paket.get("caption", "") + "\n\n" + hashtag + sumber).strip()
        kategori = "20" if vod.get("format") == "gaming916" else "24"
        try:
            vid = upload(tok, p, judul, deskripsi, [t for t in tags if t], kategori)
            catatan[str(p.relative_to(FOLDER))] = vid
            save(CATATAN, catatan)
            ok += 1
            print(f"OK  {judul}  → https://youtu.be/{vid} (privat)")
        except Exception as e:  # noqa: BLE001
            gagal += 1
            print(f"X   {judul}: {e}")
            if "uploadlimitexceeded" in str(e).lower() or "quota" in str(e).lower():
                print("⏸️ Batas upload harian YouTube tercapai. Klip sisanya aman di Drive, coba lagi besok.")
                break
    sisa = len(belum) - ok
    gh_lapor("klip", status=None,
             ringkasan=f"{ok} klip terupload ke YouTube (privat)." + (" Batas upload harian tercapai, sisanya besok." if gagal else ""),
             menunggu=[f"Buka YouTube Studio: ubah {ok} klip privat jadi Publik/Terjadwal"] if ok else None,
             angka=[{"label": "Terupload", "nilai": f"{ok} klip"}, {"label": "Belum upload", "nilai": f"{sisa} klip"}])
    print(f"\nSelesai: {ok} terupload, {gagal} gagal, {sisa} belum. Cek YouTube Studio → Konten.")


main()
