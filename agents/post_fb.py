#!/usr/bin/env python3
"""Salin post yang sudah tayang di Threads ke Halaman Facebook.

Diam saja kalau FB_PAGE_TOKEN belum diisi.
Sekali jalan maksimal 1 post, hanya yang tayang di Threads dalam JENDELA_JAM
terakhir, jadi antrean lama tidak ikut membanjiri Halaman.
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANTREAN = os.path.join(ROOT, "data", "antrean.json")
_isi = os.environ.get("FB_PAGE_TOKEN", "")
_cocok = re.search(r"EA[A-Za-z0-9_-]{40,}", _isi)  # toleran kalau satu baris JSON ikut tersalin
TOKEN = _cocok.group(0) if _cocok else _isi.strip()
BASE = os.environ.get("FB_API", "https://graph.facebook.com/v27.0")
HALAMAN = os.environ.get("FB_HALAMAN", "1636227042899907")  # Acuan Belanja; ID publik, bukan rahasia
WIB = timezone(timedelta(hours=7))
FORMAT = "%Y-%m-%d %H:%M WIB"
JENDELA_JAM = 12
MAKS_COBA = 3


def http(jalur, data=None):
    isi = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(BASE + jalur, data=isi, headers={
        "Authorization": "Bearer " + TOKEN, "User-Agent": "KantorAI/1.0"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read())


def waktu(a):
    try:
        return datetime.strptime(a["terkirim"], FORMAT).replace(tzinfo=WIB)
    except (KeyError, TypeError, ValueError):
        return None


def pilih(antrean, now):
    batas = now - timedelta(hours=JENDELA_JAM)
    calon = [a for a in antrean
             if a.get("teks") and a.get("link") and not a.get("fb_terkirim")
             and not a.get("fb_cek_manual") and a.get("fb_coba", 0) < MAKS_COBA
             and waktu(a) and waktu(a) >= batas]
    return max(calon, key=waktu) if calon else None


def main():
    if not TOKEN:
        print("[fb] FB_PAGE_TOKEN belum diisi, dilewati")
        return 0
    now = datetime.now(WIB)
    with open(ANTREAN, encoding="utf-8") as f:
        antrean = json.load(f)
    a = pilih(antrean, now)
    if not a:
        print("[fb] tidak ada post baru")
        return 0

    try:
        # "category" hanya ada di Halaman; token pribadi ditolak di sini.
        hal = http("/me?fields=id,name,category")
        if not hal.get("category") or str(hal.get("id")) != HALAMAN:
            print(f"[fb] token bukan milik Halaman Acuan Belanja ({hal.get('name')}), batal", file=sys.stderr)
            return 1
        print(f"[fb] Halaman: {hal.get('name')}")
    except Exception as e:
        rinci = e.read().decode()[:300] if isinstance(e, urllib.error.HTTPError) else str(e)
        print(f"[fb] token gagal dicek: {rinci}", file=sys.stderr)
        return 1

    kode = 1
    try:
        hasil = http(f"/{hal['id']}/feed", {"message": a["teks"].strip(), "link": a["link"].strip()})
        a["fb_terkirim"] = now.strftime(FORMAT)
        a["fb_post_id"] = hasil.get("id")
        a.pop("fb_error", None)
        print(f"[fb] terkirim: {a.get('judul', '')}")
        kode = 0
    except urllib.error.HTTPError as e:
        a["fb_coba"] = a.get("fb_coba", 0) + 1
        a["fb_error"] = f"HTTP {e.code}: {e.read().decode()[:300]}"
        print(f"[fb] gagal: {a['fb_error']}", file=sys.stderr)
    except Exception as e:
        # Koneksi putus: post mungkin sudah tayang. Jangan diulang supaya tidak dobel.
        a["fb_cek_manual"] = True
        a["fb_error"] = f"{type(e).__name__}: {e}"
        print(f"[fb] hasil tidak pasti, cek Halaman: {a['fb_error']}", file=sys.stderr)

    with open(ANTREAN, "w", encoding="utf-8") as f:
        json.dump(antrean, f, ensure_ascii=False, indent=1)
    return kode


if __name__ == "__main__":
    sys.exit(main())
