/**
 * ✏️ UBAH DI SINI: nama kantor, ruangan, agen, jadwal, dan data contoh.
 * Semua yang tampil di kantor diambil dari file ini. Nama dan angka di bawah fiktif.
 */

import laporanAgen from './laporan.json';
import type { GayaId } from './gaya/daftar';

export const KANTOR = {
  nama: 'Kantor Klip',
  /** Baris kecil di bawah nama (mis. nama perusahaan). */
  subjudul: 'Momen Streamer Sub Indo',
};

/**
 * Gaya 3D kantor (lihat README, "Ganti gaya 3D"): 'asli' | 'clay' | 'felt' | 'voxel' | 'vinyl' | 'diorama' | 'kayu' |
 * 'stickman' | 'pulau' | 'toko' | 'menara' | 'taman' | 'gedung30' | 'hologram' | 'angkringan' | 'pecellele' | 'bakso'. Bisa ditimpa lewat ?gaya=<id> atau pemilih di layar.
 */
export const GAYA: GayaId = 'asli';
/** Tombol pemilih gaya di pojok kanan bawah. false = sembunyikan (mis. untuk video final). */
export const TAMPIL_PEMILIH_GAYA = true;

/** Tiga ruangan dari kiri ke kanan. Lebarnya ikut `x0`–`x1` (meter), lantainya `warna`, karpetnya `karpet`. */
export const RUANGAN = [
  { key: 'bizdev', label: 'Radar', x0: -7, x1: -1.8, warna: '#e9d9c4', karpet: '#e4572e' },
  { key: 'keuangan', label: 'Ruang Klip', x0: -1.8, x1: 2, warna: '#efe3cf', karpet: '#f2b134' },
  { key: 'studio', label: 'Sub Indo', x0: 2, x1: 7, warna: '#e3d6c6', karpet: '#3a86ff' },
] as const;
export type RoomKey = (typeof RUANGAN)[number]['key'];

export interface Agen {
  key: string;
  nama: string;
  /** Tugasnya, satu baris. */
  tugas: string;
  ruang: RoomKey;
  /** Warna baju. */
  warna: string;
  /** Posisi meja (x kiri–kanan −7…7, z belakang–depan −3…3). */
  x: number;
  z: number;
}

/** Empat agen Kantor Klip. */
export const AGEN: Agen[] = [
  { key: 'pantau', nama: 'Bayu', tugas: 'Pantau VOD streamer', ruang: 'bizdev', warna: '#e4572e', x: -5.2, z: -1.4 },
  { key: 'tren', nama: 'Rani', tugas: 'Cari tren & streamer baru', ruang: 'bizdev', warna: '#8e6bd8', x: -3.2, z: 1.0 },
  { key: 'klip', nama: 'Klara', tugas: 'Potong & render (Klipku)', ruang: 'keuangan', warna: '#f2b134', x: 0.1, z: -0.2 },
  { key: 'subindo', nama: 'Sinta', tugas: 'Sub Indo & judul', ruang: 'studio', warna: '#3a86ff', x: 4.5, z: -0.2 },
];

export type Aktivitas = 'kerja' | 'laporan' | 'belajar';

/** Jadwal kerja (WIB). `agen: '*'` = semua agen. `hari` 1 = Senin … 7 = Minggu. `menit` = lama tampil. */
export const JADWAL: { agen: string[] | '*'; mulai: string; menit: number; hari: number[]; aktivitas: Aktivitas; label: string }[] = [
  { agen: ['pantau'], mulai: '06:32', menit: 30, hari: [1, 2, 3, 4, 5, 6, 7], aktivitas: 'kerja', label: 'cek VOD live semalam…' },
  { agen: ['klip'], mulai: '07:10', menit: 60, hari: [1, 2, 3, 4, 5, 6, 7], aktivitas: 'kerja', label: 'memotong momen terbaik…' },
  { agen: ['subindo'], mulai: '07:55', menit: 45, hari: [1, 2, 3, 4, 5, 6, 7], aktivitas: 'kerja', label: 'menerjemahkan sub Indo…' },
  { agen: ['tren'], mulai: '05:23', menit: 30, hari: [1, 2, 3, 4, 5, 6, 7], aktivitas: 'kerja', label: 'scan trending YouTube…' },
  { agen: ['pantau'], mulai: '19:30', menit: 20, hari: [1, 2, 3, 4, 5, 6, 7], aktivitas: 'kerja', label: 'cek live Windah malam ini…' },
  { agen: '*', mulai: '11:30', menit: 25, hari: [1, 2, 3, 4, 5, 6, 7], aktivitas: 'laporan', label: 'menyusun laporan klip…' },
  { agen: '*', mulai: '20:00', menit: 120, hari: [1, 2, 3, 4, 5, 6, 7], aktivitas: 'belajar', label: 'belajar tren Shorts…' },
];

/** Jam kantor: di luar jadwal, agen "siap menerima perintah" (atau ngopi, lihat papan, ngobrol). */
export const JAM_KANTOR = { buka: '06:30', tutup: '22:00' };

export interface StatusAgen {
  aktivitas: 'kerja' | 'laporan' | 'belajar' | 'siaga';
  label: string;
  /** ISO waktu; lewat dari ini status dianggap basi (agen kembali siaga). */
  sampai?: string;
}

export interface Laporan {
  /** Status live dari agen asli (Pemantau / Colab). */
  status?: StatusAgen;
  /** ISO waktu laporan terakhir ditulis. */
  diperbarui?: string;
  /** Ringkasan hari ini (gelembung di atas kepala). */
  ringkasan?: string;
  /** Butir yang menunggu keputusanmu (tanda "!" dan Mission Board). */
  menunggu?: string[];
  /** Butir mendesak (mejanya berkedip). */
  mendesak?: string[];
  /** Angka hari ini (Mission Board). Jangan isi nominal uang kalau videonya mau dibagikan. */
  angka?: { label: string; nilai: string }[];
}

/**
 * Laporan hari ini per agen. Ini data contoh; untuk data asli, isi dari API/JSON agenmu (lihat README, "Sambungkan agen
 * asli").
 */
export const LAPORAN: Record<string, Laporan> = laporanAgen;

/** Timelapse: satu hari dalam tiga babak (detik = lama tiap babak di video). */
export const BABAK = [
  { dari: '06:28', sampai: '08:44', detik: 12, judul: 'Pagi · pantau, klip, sub Indo' },
  { dari: '11:24', sampai: '11:58', detik: 9, judul: 'Siang · laporan klip' },
  { dari: '19:52', sampai: '20:26', detik: 9, judul: 'Malam · belajar tren' },
];
