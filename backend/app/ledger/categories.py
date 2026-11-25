from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Group = Literal[
    "revenue",
    "cogs",
    "opex",
    "other_income",
    "other_expense",
    "tax",
    "capex",
    "equity",
    "transfer",
    "unknown",
]
PNL_GROUPS: tuple[Group, ...] = (
    "revenue",
    "cogs",
    "opex",
    "other_income",
    "other_expense",
    "tax",
)


@dataclass(frozen=True)
class Category:
    name: str
    group: Group
    direction: Literal["in", "out", "any"]
    description: str
    threshold: float = 0.8


CATEGORIES: tuple[Category, ...] = (
    Category(
        "Pendapatan Usaha (Penjualan Produk)",
        "revenue",
        "in",
        "penjualan produk (marketplace, toko, reseller)",
    ),
    Category(
        "Pendapatan Usaha (Penjualan Lainnya)",
        "revenue",
        "in",
        "pemasukan penjualan lain di luar produk utama",
    ),
    Category(
        "Pendapatan Usaha (Workshop)",
        "revenue",
        "in",
        "pemasukan dari kegiatan workshop/pelatihan yang diadakan",
    ),
    Category(
        "Bahan Baku",
        "cogs",
        "out",
        "pembelian bahan produksi: tepung, mocaf, jagung, bumbu, kemasan produksi",
    ),
    Category(
        "Biaya-Gaji Karyawan",
        "opex",
        "out",
        "gaji, upah, lembur, fee produksi, bagi hasil karyawan",
    ),
    Category("Biaya-Konsumsi", "opex", "out", "makan, minum, konsumsi rapat/acara"),
    Category(
        "Biaya-Perlengkapan Kantor dan Administrasi",
        "opex",
        "out",
        "ATK, print, perlengkapan kantor, administrasi",
    ),
    Category(
        "Biaya-Transportasi",
        "opex",
        "out",
        "bensin, parkir, ojek, perjalanan dan kendaraan kantor",
    ),
    Category(
        "Biaya-Ongkir",
        "opex",
        "out",
        "ongkos kirim paket, ekspedisi, kurir, ongkir affiliate",
    ),
    Category("Biaya-Perbaikan Bangunan", "opex", "out", "perbaikan fasilitas/bangunan"),
    Category(
        "Biaya-Operasional",
        "opex",
        "out",
        "listrik, air, internet, kebersihan, kardus, pengeluaran rutin kecil",
    ),
    Category(
        "Biaya-Marketing",
        "opex",
        "out",
        "iklan, ads marketplace, influencer, promosi, foto/video produk",
    ),
    Category(
        "Biaya-Pelatihan",
        "opex",
        "out",
        "fee mentoring, kursus, pelatihan yang diikuti perusahaan",
    ),
    Category(
        "Biaya-R&D", "opex", "out", "uji lab, sampel, riset dan pengembangan produk"
    ),
    Category(
        "Biaya-Sosial", "opex", "out", "bantuan, donasi, kegiatan sosial, iuran warga"
    ),
    Category(
        "Pendapatan Bunga",
        "other_income",
        "in",
        "bunga/jasa giro dari bank",
        threshold=0.6,
    ),
    Category(
        "Biaya Admin Bank",
        "other_expense",
        "out",
        "biaya administrasi rekening, biaya transfer bank",
    ),
    Category(
        "Biaya Admin Flip",
        "other_expense",
        "out",
        "selisih biaya layanan Flip di atas nominal ke penerima",
    ),
    Category(
        "Pajak",
        "tax",
        "out",
        "pajak, MPN, BPJS ketenagakerjaan perusahaan",
        threshold=0.7,
    ),
    Category(
        "Pembelian Aset", "capex", "out", "pembelian peralatan, mesin, aset tetap"
    ),
    Category(
        "Modal dan Prive",
        "equity",
        "any",
        "setoran modal pemilik atau pengambilan pribadi pemilik",
    ),
    Category(
        "Transfer Antar Rekening",
        "transfer",
        "any",
        "perpindahan dana antar rekening/kas milik perusahaan",
    ),
    Category(
        "Lain-lain",
        "unknown",
        "any",
        "tidak cocok dengan kategori lain, perlu ditinjau",
        threshold=1.01,
    ),
)
BY_NAME = {c.name: c for c in CATEGORIES}
FALLBACK = "Lain-lain"

ALIASES = {
    "persediaan": "Bahan Baku",
    "beban operasional r&d": "Biaya-R&D",
    "beban operasional pelatihan": "Biaya-Pelatihan",
    "beban operasional perlengkapan kantor dan administrasi": "Biaya-Perlengkapan Kantor dan Administrasi",
    "biaya perlengkapan kantor dan aministrasi": "Biaya-Perlengkapan Kantor dan Administrasi",
    "beban operasional transportasi": "Biaya-Transportasi",
    "beban operasional gaji karyawan": "Biaya-Gaji Karyawan",
    "biaya pembelian aset": "Pembelian Aset",
    "biaya admin": "Biaya Admin Bank",
    "bunga": "Pendapatan Bunga",
}
AMBIGUOUS = {"transfer antar bank", "beban lain", "saldo awal"}


def key(label: str) -> str:
    return " ".join(re.sub(r"[-_/]", " ", label.lower()).split())


KEYED = {key(c.name): c.name for c in CATEGORIES} | ALIASES


def canonical(label: str | None) -> str | None:
    if not label or key(label) in AMBIGUOUS:
        return None
    return KEYED.get(key(label))


def fits_direction(category: str, direction: str) -> bool:
    c = BY_NAME[category]
    return c.direction in ("any", direction)


def group_of(category: str | None) -> Group:
    return BY_NAME[category].group if category in BY_NAME else "unknown"


def prompt_list() -> str:
    return "\n".join(f"- {c.name} [{c.direction}]: {c.description}" for c in CATEGORIES)
