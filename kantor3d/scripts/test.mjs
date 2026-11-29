// Tes logika kantor: node scripts/test.mjs
import assert from 'node:assert/strict';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';
import { runnerImport } from 'vite';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const O = (await runnerImport(path.join(root, 'src/office.ts'), { root, configFile: false, cacheDir: path.join(os.tmpdir(), 'kantor-vite'), logLevel: 'error' })).module;

let n = 0;
const t = (name, fn) => {
  fn();
  n++;
};
t('jadwal pagi, laporan, belajar, libur', () => {
  assert.equal(O.agentDoing('pantau', 1, '06:40').label, 'cek VOD live semalam…');
  assert.equal(O.agentDoing('klip', 1, '07:20').activity, 'kerja');
  assert.equal(O.agentDoing('subindo', 1, '11:40').activity, 'laporan');
  assert.equal(O.agentDoing('subindo', 6, '21:00').activity, 'belajar');
  assert.equal(O.agentDoing('pantau', 1, '10:00').activity, 'siaga');
  assert.equal(O.agentDoing('pantau', 1, '23:00').activity, 'pulang');
  assert.equal(O.agentDoing('pantau', 1, '05:00').activity, 'pulang');
  assert.equal(O.agentDoing('pantau', 6, '06:40', true).activity, 'kerja');
});
t('timelapse tiga babak, berulang', () => {
  assert.equal(O.LAPSE_SECONDS, 30);
  assert.equal(O.lapseAt(0).time, '06:28');
  assert.equal(O.lapseAt(16).act, 1);
  assert.equal(O.lapseAt(30).time, '06:28');
});
t('agen santai pergi dan kembali', () => {
  const seen = new Set();
  for (let x = 0; x < 48; x += 0.5) seen.add(O.idleAt('pantau', x).spot);
  assert.ok(seen.has('meja') && seen.size >= 3);
});
t('meja dan Mission Board', () => {
  const desks = O.officeDesks(1, '10:00');
  assert.equal(desks.length, 4);
  assert.ok(desks.every((d) => d.bubble));
  assert.ok(O.missionBoard(desks).items.length >= 3);
});
t('parameter URL', () => {
  assert.deepEqual(O.params(new URLSearchParams('timelapse=1&rekam=1&jam=08.10')), { lapse: true, rec: true, time: '08:10', alwaysWork: true });
});
t('mode live dari laporan.json', () => {
  const now = Date.parse('2026-11-29T03:00:00Z');
  const live = {
    klip: { status: { aktivitas: 'kerja', label: 'memotong VOD…', sampai: '2026-11-29T04:00:00Z' }, ringkasan: 'sedang kerja', angka: [{ label: 'Klip', nilai: '5' }] },
    subindo: { status: { aktivitas: 'kerja', label: 'basi', sampai: '2026-11-29T02:00:00Z' } },
  };
  const d = O.officeDesks(1, '10:00', false, live, now);
  const by = Object.fromEntries(d.map((x) => [x.agen.key, x]));
  assert.equal(by.klip.doing.label, 'memotong VOD…');
  assert.equal(by.subindo.doing.activity, 'siaga');
  assert.equal(by.pantau.doing.activity, 'siaga');
  assert.equal(O.officeDesks(1, '23:30', false, live, now).find((x) => x.agen.key === 'pantau').doing.activity, 'pulang');
  assert.equal(O.missionBoard(d).metrics.length, 1);
  assert.equal(O.liveDoing({ status: { aktivitas: 'ngawur', label: 'x' } }, now), null);
  assert.equal(O.lastUpdate({ a: { diperbarui: '2026-11-29T01:00:00Z' }, b: { diperbarui: '2026-11-29T02:00:00Z' } }), '2026-11-29T02:00:00Z');
});
const G = (await runnerImport(path.join(root, 'src/gaya/daftar.ts'), { root, configFile: false, cacheDir: path.join(os.tmpdir(), 'kantor-vite'), logLevel: 'error' })).module;
t('16 gaya + asli, urutan pilihan gaya', () => {
  assert.equal(G.DAFTAR_GAYA.length, 17);
  assert.equal(new Set(G.DAFTAR_GAYA.map((g) => g.id)).size, 17);
  assert.equal(G.DAFTAR_GAYA.filter((g) => g.jenis === 'paduan').length, 9);
  assert.equal(G.gayaAwal('clay', 'voxel', 'asli'), 'clay');
  assert.equal(G.gayaAwal('ngawur', 'voxel', 'asli'), 'voxel');
  assert.equal(G.gayaAwal(null, null, 'taman'), 'taman');
  assert.equal(G.gayaAwal(null, 'x', 'y'), 'asli');
  assert.equal(G.cariGaya('ngawur').id, 'asli');
});
console.log(`${n} tes lulus`);
