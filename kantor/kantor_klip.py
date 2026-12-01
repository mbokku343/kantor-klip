"""Kantor Klip - menjalankan mesin Klipku tanpa aplikasi Windows (Colab / Linux).

Alur: download -> transkrip (Groq) -> pilih momen (Groq) -> [terjemah sub Indo] -> render.
API key dibaca dari env GROQ_API_KEY (bukan Windows Credential Manager).

Contoh:
  python kantor_klip.py --engine /content/klipku --output /content/drive/MyDrive/KantorKlip \
      --url "https://www.youtube.com/watch?v=..." --format face916 --clips 5 --sub-indo
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--engine", required=True, help="folder repo klipku")
ap.add_argument("--output", required=True, help="folder hasil klip")
ap.add_argument("--url")
ap.add_argument("--file")
ap.add_argument("--format", default="face916",
                choices=["face916", "gaming916", "blurbg916", "square", "landscape"])
ap.add_argument("--clips", type=int, default=5)
ap.add_argument("--duration", default="30-60", choices=["30", "60", "30-60"])
ap.add_argument("--resolution", default="1080p", choices=["720p", "1080p", "2k", "4k"])
ap.add_argument("--style", default="builtin-tegas-kuning")
ap.add_argument("--prompt", default="", help="fokus momen, misal: momen lucu dan kaget")
ap.add_argument("--hook", action="store_true", help="hook mode: 5 detik paling seru di awal")
ap.add_argument("--title-overlay", action="store_true", help="tampilkan judul hook di atas video")
ap.add_argument("--sub-indo", action="store_true", help="terjemahkan caption & judul ke bahasa Indonesia")
ap.add_argument("--translate-model", default="llama-3.3-70b-versatile")
ap.add_argument("--antrean", action="store_true", help="kerjakan VOD berstatus 'baru' di antrean.json repo")
ap.add_argument("--maks", type=int, default=3, help="maksimal VOD dari antrean per jalan")
ap.add_argument("--repo", default=os.environ.get("KANTOR_REPO", ""), help="owner/repo untuk laporan & antrean")
ap.add_argument("--fake-ai", action="store_true", help=argparse.SUPPRESS)  # untuk uji tanpa internet
args = ap.parse_args()
if not args.antrean and bool(args.url) == bool(args.file):
    sys.exit("Isi salah satu: --url, --file, atau --antrean")

engine = Path(args.engine).resolve()
os.environ["KLIPKU_ENGINE"] = str(engine)
os.environ.setdefault("KLIPKU_DATA", str(Path.home() / ".klipku"))
os.environ["KLIPKU_OUTPUT"] = str(Path(args.output).resolve())
sys.path.insert(0, str(engine / "backend"))

import config  # noqa: E402
import ytdlp_update  # noqa: E402

ytdlp_update.activate()

import keys  # noqa: E402

GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()
keys.get = lambda provider: GROQ_KEY if provider == "groq" else os.environ.get(f"{provider.upper()}_API_KEY")

import db  # noqa: E402
import pipeline  # noqa: E402
import styles  # noqa: E402

if not GROQ_KEY and not args.fake_ai:
    sys.exit("GROQ_API_KEY belum diisi.")

# ---------------------------------------------------------------- terjemahan

INDO_LANGS = {"id", "indonesian", "indonesia", "ms", "malay"}

SYSTEM_TR = (
    "Kamu penerjemah subtitle untuk channel klip livestream berbahasa Indonesia. "
    "Terjemahkan setiap baris ke bahasa Indonesia santai/gaul yang natural seperti obrolan anak muda, "
    "singkat dan enak dibaca cepat. Jangan terjemahkan nama orang, nama game, atau istilah yang umum dipakai "
    "apa adanya (bro, chat, stream). Pertahankan emosi dan teriakan. Jawab HANYA JSON dengan kunci yang sama "
    "persis seperti input: {\"1\": \"...\", \"2\": \"...\"}."
)


def groq_json(payload: dict, system: str) -> dict:
    if args.fake_ai:  # uji lokal: "terjemahan" palsu
        return {k: "[ID] " + v for k, v in payload.items()}
    import httpx
    body = {
        "model": args.translate_model,
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
    }
    for attempt in range(6):
        r = httpx.post("https://api.groq.com/openai/v1/chat/completions", json=body, timeout=90,
                       headers={"Authorization": f"Bearer {GROQ_KEY}"})
        if r.status_code == 429 or r.status_code >= 500:
            wait = float(r.headers.get("retry-after") or 0) or 10 * (attempt + 1)
            print(f"  (Groq sibuk/limit, tunggu {wait:.0f} dtk)")
            time.sleep(min(wait, 90))
            continue
        r.raise_for_status()
        txt = r.json()["choices"][0]["message"]["content"]
        try:
            return json.loads(txt)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", txt, re.S)
            if m:
                return json.loads(m.group(0))
    raise RuntimeError("Terjemahan gagal setelah beberapa kali coba")


def translate_lines(lines: list[str], batch=30) -> list[str]:
    out = list(lines)
    for b in range(0, len(lines), batch):
        chunk = {str(i + 1): t for i, t in enumerate(lines[b:b + batch])}
        res = groq_json(chunk, SYSTEM_TR)
        for i in range(len(chunk)):
            v = res.get(str(i + 1))
            if isinstance(v, str) and v.strip():
                out[b + i] = v.strip()
    return out


def clip_ranges(c) -> list[tuple[float, float]]:
    try:
        segs = json.loads(c.get("segments") or "[]")
    except ValueError:
        segs = []
    if segs:
        return [(float(s["s"]), float(s["e"])) for s in segs]
    return [(float(c["start_s"]), float(c["end_s"]))]


DITERJEMAHKAN = {"klip": 0}


def translate_session(sid: str):
    s = db.one("SELECT * FROM sessions WHERE id=?", (sid,))
    lang = (s.get("language") or "").lower()
    if lang in INDO_LANGS:
        print("Video sudah berbahasa Indonesia; caption tidak diterjemahkan, judul hook dirapikan.")
        rapikan_judul(sid)
        return
    tr = db.one("SELECT words, segments FROM transcripts WHERE session_id=?", (sid,))
    words = json.loads(tr["words"])
    segments = json.loads(tr["segments"])
    clips = db.all_("SELECT * FROM clips WHERE session_id=? ORDER BY rank", (sid,))
    ranges = [r for c in clips for r in clip_ranges(c)]
    pad = 2.0
    use = [sg for sg in segments
           if any(sg["e"] > a - pad and sg["s"] < b + pad for a, b in ranges)]
    if not use:
        return
    print(f"Menerjemahkan {len(use)} baris caption ke bahasa Indonesia...")
    indo = translate_lines([sg["text"] for sg in use])

    used = set()
    new_words = []
    for sg, text in zip(use, indo):
        idx = [i for i, w in enumerate(words)
               if i not in used and sg["s"] <= (w["s"] + w["e"]) / 2 < sg["e"]]
        if idx:
            t0, t1 = words[idx[0]]["s"], words[idx[-1]]["e"]
        else:
            t0, t1 = sg["s"], sg["e"]
        used.update(idx)
        toks = text.split()
        if not toks or t1 <= t0:
            continue
        weights = [len(t) + 2 for t in toks]
        total = sum(weights)
        t = t0
        for tok, wgt in zip(toks, weights):
            d = (t1 - t0) * wgt / total
            new_words.append({"t": tok, "s": round(t, 3), "e": round(t + d, 3)})
            t += d
    kept = [w for i, w in enumerate(words) if i not in used]
    merged = sorted(kept + new_words, key=lambda w: w["s"])
    db.exec_("UPDATE transcripts SET words=? WHERE session_id=?",
             (json.dumps(merged, ensure_ascii=False), sid))

    DITERJEMAHKAN["klip"] += len(clips)
    rapikan_judul(sid)


SYSTEM_JUDUL = (
    "Kamu editor judul YouTube Shorts berbahasa Indonesia untuk channel klip streamer. Untuk setiap judul: "
    "tulis ulang dalam bahasa Indonesia santai yang bikin penasaran tapi jujur (maks 70 karakter); "
    "kalau judul berisi dialog bahasa Inggris, terjemahkan; ganti kata kasar/umpatan (fuck, shit, damn, anjing, dll.) "
    "dengan kata yang sopan atau sensor (mis. 'astaga', 'gila'); jangan pakai emoji; pertahankan nama orang dan nama game. "
    "Jawab HANYA JSON dengan kunci yang sama persis seperti input."
)


def rapikan_judul(sid: str):
    clips = db.all_("SELECT id, hook_title FROM clips WHERE session_id=? ORDER BY rank", (sid,))
    titles = [c["hook_title"] or "" for c in clips]
    if not any(titles):
        return
    print("Merapikan judul hook (bahasa Indonesia, tanpa kata kasar)...")
    hasil = groq_json({str(i + 1): t for i, t in enumerate(titles)}, SYSTEM_JUDUL)
    for i, c in enumerate(clips):
        t = hasil.get(str(i + 1))
        if isinstance(t, str) and t.strip():
            db.update("clips", c["id"], {"hook_title": t.strip()[:80]})


_orig_render = pipeline._run_render


def _render_with_translation(sid, clip_ids, job):
    if args.sub_indo and clip_ids is None:
        lapor_status("subindo", "menerjemahkan sub Indo…", menit=40)
        try:
            translate_session(sid)
        finally:
            lapor_status("subindo", None)
    lapor_status("klip", "merender klip 9:16…", menit=180)
    return _orig_render(sid, clip_ids, job)


pipeline._run_render = _render_with_translation

# ---------------------------------------------------------------- AI palsu untuk uji lokal

if args.fake_ai:
    def _fake_transcribe(src, duration, work, key, language, job, emit):
        lines = ["oh my god chat look at this", "bro what is he doing right now",
                 "no way that just happened", "let's go we won the game"]
        words, segs, t = [], [], 1.0
        while t < duration - 4:
            for ln in lines:
                st = t
                for w in ln.split():
                    words.append({"t": w, "s": round(t, 2), "e": round(t + 0.35, 2)})
                    t += 0.4
                segs.append({"s": st, "e": t, "text": ln})
                t += 0.6
        return {"engine": "fake", "words": words, "segments": segs, "language": "English"}

    def _fake_detect(tr, duration, n, dur_opt, provider, model, key, job, emit, **kw):
        return [{"start_s": 5.0 + i * 20, "end_s": 20.0 + i * 20, "score_total": 90 - i, "score_hook": 90,
                 "score_flow": 80, "score_value": 80, "reason": "uji", "hook_title": f"He did not expect this {i + 1}"}
                for i in range(n)]

    pipeline.transcribe_online = _fake_transcribe
    pipeline.detect = _fake_detect

# ---------------------------------------------------------------- lapor ke kantor 3D (GitHub)

GH_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
REPO = args.repo.strip()
GH_API = os.environ.get("KANTOR_GH_API", "https://api.github.com")


def gh_baca(path: str):
    if not (GH_TOKEN and REPO):
        return None
    import base64
    import httpx
    r = httpx.get(f"{GH_API}/repos/{REPO}/contents/{path}", timeout=30,
                  headers={"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json"})
    r.raise_for_status()
    return json.loads(base64.b64decode(r.json()["content"]).decode("utf-8") or "{}")


def _iso(t=None):
    t = t or time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def gh_ubah(path: str, ubah, pesan: str):
    """Baca file JSON di repo, ubah lewat fungsi `ubah(data)`, tulis lagi. Diam saja kalau repo/token kosong."""
    if not (GH_TOKEN and REPO):
        return None
    import base64
    import httpx
    url = f"{GH_API}/repos/{REPO}/contents/{path}"
    h = {"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json"}
    for _ in range(4):
        try:
            r = httpx.get(url, headers=h, timeout=30)
            sha, data = None, {}
            if r.status_code == 200:
                j = r.json()
                sha = j["sha"]
                data = json.loads(base64.b64decode(j["content"]).decode("utf-8") or "{}")
            data = ubah(data)
            body = {"message": pesan, "content": base64.b64encode(
                (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()).decode()}
            if sha:
                body["sha"] = sha
            w = httpx.put(url, headers=h, json=body, timeout=30)
            if w.status_code in (200, 201):
                return data
            if w.status_code not in (409, 422):
                print(f"  (lapor {path} gagal: HTTP {w.status_code})")
                return None
        except Exception as e:  # noqa: BLE001  laporan gagal tidak boleh menghentikan klip
            print(f"  (lapor {path} gagal: {e})")
            return None
        time.sleep(2)
    return None


def lapor(agen: str, **isi):
    def f(d):
        cur = d.get(agen) or {}
        for k, v in isi.items():
            if v is None:
                cur.pop(k, None)
            else:
                cur[k] = v
        cur["diperbarui"] = _iso()
        d[agen] = cur
        return d
    gh_ubah("laporan.json", f, f"Laporan {agen}")


def lapor_status(agen: str, label, menit=60):
    if label:
        lapor(agen, status={"aktivitas": "kerja", "label": label, "sampai": _iso(time.time() + menit * 60)})
    else:
        lapor(agen, status=None)


# ---------------------------------------------------------------- jalan

db.init()
styles.seed()
pipeline.start_worker()

NAMA = {"queued": "Antre", "fetch": "Download video", "transcribe": "Transkrip",
        "detect": "AI memilih momen", "render": "Render klip", "done": "Selesai"}


def run_one(url=None, file=None, fmt=None, label="", fokus=None, bahasa=None):
    params = {
        "url": url, "file_path": file, "format": fmt or args.format, "clip_count": args.clips,
        "clip_duration": args.duration, "resolution": args.resolution, "caption_style_id": args.style,
        "prompt": fokus or args.prompt, "hook_clip_on": args.hook, "title_overlay": args.title_overlay,
        "subtitle_on": True, "provider": "groq", "transcribe_mode": "online",
        "output_dir": str(Path(args.output).resolve()),
        "language": bahasa if bahasa in ("id", "en") else None,
    }
    lapor_status("klip", f"memotong {label or 'video'}…"[:60], menit=180)
    sess = pipeline.create_session(params)
    sid = sess["id"]
    print(f"Sesi {sid[:8]} dimulai: {label or url or file}")
    last_stage, seq = None, 0
    while True:
        for e in pipeline.events_since(sid, seq, 5.0):
            seq = e["seq"] + 1
            if e["kind"] == "log":
                print("  " + e["text"].splitlines()[0])
        s = db.one("SELECT stage, error FROM sessions WHERE id=?", (sid,))
        if s["stage"] != last_stage:
            last_stage = s["stage"]
            print(f"== {NAMA.get(last_stage, last_stage)}")
        if s["stage"] in ("done", "error", "cancelled"):
            break
    s = db.one("SELECT * FROM sessions WHERE id=?", (sid,))
    clips = db.all_("SELECT rank, hook_title, status, error FROM clips WHERE session_id=? ORDER BY rank", (sid,))
    jadi = [c for c in clips if c["status"] == "done"]
    if s["stage"] != "done":
        print(f"GAGAL: {s.get('error')}")
    else:
        print(f"\nHasil di: {pipeline.result_dir(s)}")
        for c in clips:
            mark = "OK " if c["status"] == "done" else "X  "
            print(f"{mark}{c['rank']:02d}. {c['hook_title']}" + (f"  ({c['error']})" if c["error"] else ""))
    return {"ok": s["stage"] == "done" and bool(jadi), "error": s.get("error"), "jadi": jadi,
            "judul": s.get("title") or label}


total_klip, sumber, gagal = 0, [], []
if args.antrean:
    if not (GH_TOKEN and REPO):
        sys.exit("Mode antrean butuh GITHUB_TOKEN dan --repo.")
    data = gh_baca("antrean.json") or {}
    def macet(x):  # dihentikan di tengah jalan (Colab putus/dihentikan): boleh diulang setelah 3 jam
        try:
            t = time.mktime(time.strptime(x.get("diproses", ""), "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
        except (ValueError, OverflowError):
            return True
        return time.time() - t > 3 * 3600
    calon = [x for x in data.get("antrean", [])
             if x.get("status") == "baru" or (x.get("status") == "proses" and macet(x))]
    calon.sort(key=lambda x: not x.get("prioritas"))  # stabil: prioritas dulu, sisanya urutan asli
    tugas = calon[: args.maks]
    try:
        bahasa_streamer = {s.get("nama"): s.get("bahasa") for s in (gh_baca("streamer.json") or [])}
    except Exception:  # noqa: BLE001
        bahasa_streamer = {}
    if not tugas:
        print("Antrean kosong. Bayu belum menemukan VOD baru.")
        lapor("klip", ringkasan="Antrean kosong, tidak ada VOD untuk dipotong.", status=None)
    for x in tugas:
        def tandai(d, st, x=x):
            for y in d.get("antrean", []):
                if y.get("id") == x["id"]:
                    y["status"] = st
                    y["diproses"] = _iso()
            return d
        gh_ubah("antrean.json", lambda d: tandai(d, "proses"), f"Antrean: proses {x['id']}")
        hasil = run_one(url=x["url"], fmt=x.get("format"), label=f"{x.get('streamer', '')}: {x.get('judul', '')}",
                        fokus=(x.get("paket") or {}).get("fokus"),
                        bahasa=x.get("bahasa") or bahasa_streamer.get(x.get("streamer")))
        gh_ubah("antrean.json", lambda d: tandai(d, "selesai" if hasil["ok"] else "gagal"), f"Antrean: {x['id']}")
        if hasil["ok"]:
            total_klip += len(hasil["jadi"])
            sumber.append(x.get("streamer") or hasil["judul"])
        else:
            gagal.append(f"{x.get('streamer', '')}: {(hasil['error'] or 'gagal')[:80]}")
else:
    hasil = run_one(url=args.url, file=args.file, label=(args.url or Path(args.file).name))
    if hasil["ok"]:
        total_klip, sumber = len(hasil["jadi"]), [hasil["judul"]]
    else:
        gagal.append((hasil["error"] or "gagal")[:100])

# laporan akhir ke kantor 3D
if sumber or gagal:
    asal = ", ".join(dict.fromkeys(sumber))[:70]
    lapor("klip", status=None,
          ringkasan=(f"{total_klip} klip jadi dari {asal}." if sumber else "Pemotongan gagal, cek pesan error di Colab."),
          angka=[{"label": "Klip jadi", "nilai": f"{total_klip} klip"}],
          menunggu=([f"Cek & upload {total_klip} klip di Google Drive"] if total_klip else None),
          mendesak=(gagal[:3] or None))
    n_tr = DITERJEMAHKAN["klip"]
    if args.sub_indo and n_tr:
        lapor("subindo", status=None, ringkasan=f"Caption & judul {n_tr} klip sudah sub Indo.",
              angka=[{"label": "Sub Indo", "nilai": f"{n_tr} klip"}],
              menunggu=["Cek judul sebelum upload"])
    elif args.sub_indo and total_klip:
        lapor("subindo", status=None, ringkasan="Klip terakhir sudah berbahasa Indonesia, tidak perlu diterjemahkan.",
              menunggu=None, angka=None)
