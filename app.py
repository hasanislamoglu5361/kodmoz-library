#!/usr/bin/env python3
"""library.kodmoz.com — Kodmoz medya kütüphanesi (fotoğraf + müzik arşivi).

Tek dosya, stdlib only (Flask yok). Özellikler:
  - 1152 görsel + 646 müzik, etiketleriyle listelenir
  - Arama: etiket, konu, kavram, başlık, tür, ruh hali (Türkçe)
  - Filtre: tür (görsel/müzik), yön (dikey/yatay), lisans, kategori
  - Statik servis: /media/gorsel/<dosya>, /media/muzik/<dosya>
  - Range request desteği (müzik önizleme için)
  - JSON API: /api/ara, /api/istatistik
"""
import json
import mimetypes
import os
import re
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlparse, parse_qs

GORSEL_KOK = "/data/gorsel"          # INDEX.json + dikey/ yatay/
MUZIK_KOK = "/data/muzik"            # INDEX.json + *.mp3
PORT = 8080
SAYFA_BOYUT = 60

# --- Türkçe normalizasyon (İ/ı/I/i tuzağı) -----------------------------------
_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s",
                     "Ğ": "g", "ğ": "g", "Ü": "u", "ü": "u", "Ö": "o",
                     "ö": "o", "Ç": "c", "ç": "c"})


def tr_norm(s):
    if not s:
        return ""
    s = str(s).translate(_TR)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower().strip()


# --- Veri yükleme -------------------------------------------------------------
def gorsel_yukle():
    yol = os.path.join(GORSEL_KOK, "INDEX.json")
    if not os.path.exists(yol):
        return []
    d = json.load(open(yol, encoding="utf-8"))
    kayitlar = []
    for h, r in d.items():
        aranan = " ".join([
            r.get("konu") or "", " ".join(r.get("etiketler") or []),
            " ".join(r.get("kavramlar") or []), r.get("prompt") or "",
        ])
        kayitlar.append({
            "tip": "gorsel", "id": h,
            "dosya": r.get("dosya") or "",
            "baslik": r.get("konu") or os.path.basename(r.get("dosya") or ""),
            "etiketler": r.get("etiketler") or [],
            "kavramlar": r.get("kavramlar") or [],
            "stil": r.get("stil") or [],
            "tur": r.get("tur") or "",          # dikey / yatay
            "en": r.get("en") or 0, "boy": r.get("boy") or 0,
            "prompt": r.get("prompt") or "",
            "kullanim": r.get("kullanim") or 0,
            "aranan": tr_norm(aranan),
            "url": "/media/gorsel/" + quote(r.get("dosya") or ""),
        })
    return kayitlar


def muzik_yukle():
    yol = os.path.join(MUZIK_KOK, "INDEX.json")
    if not os.path.exists(yol):
        return []
    d = json.load(open(yol, encoding="utf-8"))
    kayitlar = []
    for ad, r in d.items():
        if not r.get("var"):
            continue                       # diskte olmayan parçaları listeleme
        aranan = " ".join([
            r.get("baslik") or "", r.get("tur") or "", r.get("ruh") or "",
            r.get("enstruman") or "", r.get("aciklama") or "",
            " ".join(r.get("etiketler") or []),
        ])
        kayitlar.append({
            "tip": "muzik", "id": ad,
            "dosya": ad,
            "baslik": r.get("baslik") or ad,
            "etiketler": r.get("etiketler") or [],
            "kavramlar": [],
            "stil": [],
            "tur": r.get("tur") or "",
            "ruh": r.get("ruh") or "",
            "enstruman": r.get("enstruman") or "",
            "bpm": r.get("bpm") or "",
            "sure": r.get("sure") or "",
            "lisans": r.get("lisans") or "",
            "atif": r.get("atif") or "",
            "puan": r.get("puan") or 0,
            "aranan": tr_norm(aranan),
            "url": "/media/muzik/" + quote(ad),
        })
    return kayitlar


_cache = {"gorsel": None, "muzik": None, "t0": 0}


def veri():
    import time
    if _cache["gorsel"] is None or time.time() - _cache["t0"] > 300:
        _cache["gorsel"] = gorsel_yukle()
        _cache["muzik"] = muzik_yukle()
        _cache["t0"] = time.time()
    return _cache["gorsel"], _cache["muzik"]


# --- Arama --------------------------------------------------------------------
def puanla(k, kelimeler):
    """Her kelime için alan ağırlıklı puan. Tüm kelimeler eşleşmeli (AND).

    KELİME SINIRI ŞART: "kod" araması "kodmoz" (her görselde marka etiketi)
    içinde de eşleşiyordu → 1152/1152 sonuç dönüyordu. Aynı tuzak "lock"⊂"clock",
    "plane"⊂"planet" için de geçerli. \b ile sınırla.
    """
    def icer(metin, kel):
        # HER İKİ UÇTA da sınır şart. Sadece \b<kel> yetmiyor: "\bkod" deseni
        # "kodmoz" ile eşleşir (kelime başında olduğu için) → 1152/1152 sonuç.
        # \b<kel>\b ile "kodmoz" elenir, "kod" tam kelime kalır.
        return re.search(r"\b" + re.escape(kel) + r"\b", metin) is not None

    skor = 0
    for kel in kelimeler:
        yerel = 0
        if icer(tr_norm(k["baslik"]), kel):
            yerel = max(yerel, 10)
        if any(icer(tr_norm(t), kel) for t in k["etiketler"]):
            yerel = max(yerel, 7)
        if any(icer(tr_norm(t), kel) for t in k["kavramlar"]):
            yerel = max(yerel, 5)
        if icer(tr_norm(k.get("tur") or ""), kel):
            yerel = max(yerel, 4)
        if icer(k["aranan"], kel):
            yerel = max(yerel, 2)
        if yerel == 0:
            return 0                      # AND: biri bile yoksa eleme
        skor += yerel
    # kısa başlık hafif bonus (daha alakalı)
    if len(k["baslik"]) <= 24:
        skor += 1
    return skor


def ara(q, tip=None, yon=None, sayfa=1):
    gorseller, muzikler = veri()
    havuz = []
    if tip in (None, "", "gorsel"):
        havuz += gorseller
    if tip in (None, "", "muzik"):
        havuz += muzikler

    if yon in ("dikey", "yatay"):
        havuz = [k for k in havuz if k["tur"] == yon]

    kelimeler = [tr_norm(w) for w in re.split(r"\s+", (q or "").strip()) if w.strip()]
    if kelimeler:
        sonuc = []
        for k in havuz:
            p = puanla(k, kelimeler)
            if p:
                k2 = dict(k)
                k2["_puan"] = p
                sonuc.append(k2)
        sonuc.sort(key=lambda x: (-x["_puan"], x["baslik"].lower()))
    elif not tip and not yon:
        # KARIŞIK VİTRİN: alfabetik sıralamada müzik ("8bit...", "A Very...")
        # tüm ilk sayfaları dolduruyor ve görseller hiç görünmüyordu.
        # Görsel/müzik dönüşümlü serpiştir, her tür kendi içinde sıralı kalsın.
        g_sirali = sorted([x for x in havuz if x["tip"] == "gorsel"],
                          key=lambda x: x["baslik"].lower())
        m_sirali = sorted([x for x in havuz if x["tip"] == "muzik"],
                          key=lambda x: x["baslik"].lower())
        sonuc, gi, mi = [], 0, 0
        while gi < len(g_sirali) or mi < len(m_sirali):
            if gi < len(g_sirali):
                sonuc.append(g_sirali[gi]); gi += 1
            if mi < len(m_sirali):
                sonuc.append(m_sirali[mi]); mi += 1
    else:
        sonuc = sorted(havuz, key=lambda x: x["baslik"].lower())

    toplam = len(sonuc)
    bas = (sayfa - 1) * SAYFA_BOYUT
    return sonuc[bas:bas + SAYFA_BOYUT], toplam


# --- HTML ---------------------------------------------------------------------
CSS = """
:root{--bg:#07110b;--bg2:#0c1810;--card:#0f1f15;--green:#22c55e;--light:#86efac;
--dark:#14532d;--dark2:#166534;--text:#f1f7f3;--gray:#97a69d;--line:#1d3327}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:Inter,-apple-system,sans-serif;
line-height:1.5;min-height:100vh}
a{color:var(--light);text-decoration:none}
a:hover{color:var(--green)}
.wrap{max-width:1400px;margin:0 auto;padding:0 24px}
header{border-bottom:1px solid var(--line);padding:20px 0;position:sticky;top:0;
background:rgba(7,17,11,.96);backdrop-filter:blur(12px);z-index:10}
.logo{font-family:'Roboto Mono',monospace;font-weight:700;font-size:20px;
display:flex;align-items:center;gap:10px}
.mono{background:linear-gradient(135deg,var(--green),var(--dark));
color:#04110a;width:32px;height:32px;border-radius:7px;display:grid;
place-items:center;font-size:17px;transform:rotate(45deg);flex-shrink:0}
.mono span{transform:rotate(-45deg)}
h1{font-size:15px;font-weight:600;color:var(--gray);margin-top:4px;
font-family:'Roboto Mono',monospace}
nav{margin-left:auto;display:flex;gap:6px;flex-wrap:wrap}
nav a{padding:7px 13px;border-radius:7px;font-size:13px;color:var(--gray);
border:1px solid transparent;font-weight:500}
nav a:hover{color:var(--light);border-color:var(--line)}
nav a.on{background:var(--dark);color:var(--light);border-color:var(--dark2)}
.arama-kutu{padding:32px 0 20px}
form{display:flex;gap:10px;flex-wrap:wrap}
input[type=search]{flex:1;min-width:240px;background:var(--bg2);border:1px solid var(--line);
color:var(--text);padding:13px 17px;border-radius:9px;font-size:15px;font-family:inherit}
input[type=search]:focus{outline:none;border-color:var(--green)}
input[type=search]::placeholder{color:#5c6b62}
button{background:var(--green);color:#04110a;border:0;padding:13px 26px;border-radius:9px;
font-weight:600;font-size:14px;cursor:pointer;font-family:inherit}
button:hover{background:var(--light)}
.istat{display:flex;gap:22px;flex-wrap:wrap;padding:0 0 22px;font-size:13px;color:var(--gray);
font-family:'Roboto Mono',monospace}
.istat b{color:var(--light);font-weight:600}
.izgara{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:14px;
padding-bottom:60px}
.kart{background:var(--card);border:1px solid var(--line);border-radius:11px;overflow:hidden;
transition:transform .14s,border-color .14s;display:flex;flex-direction:column}
.kart:hover{transform:translateY(-3px);border-color:var(--dark2)}
.kart .res{aspect-ratio:1;background:#0a1710;overflow:hidden;position:relative}
.kart.dikey .res{aspect-ratio:9/16}
.kart .res img{width:100%;height:100%;object-fit:cover;display:block}
.kart .govde{padding:11px 13px 13px;flex:1;display:flex;flex-direction:column;gap:7px}
.kart .ad{font-size:13.5px;font-weight:600;line-height:1.3;color:var(--text);
display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.kart .ad:hover{color:var(--light)}
.etk{display:flex;flex-wrap:wrap;gap:4px}
.etk a{text-decoration:none}
.etk span{font-size:10.5px;background:var(--dark);color:var(--light);padding:2.5px 7px;
border-radius:5px;font-family:'Roboto Mono',monospace;display:inline-block;
cursor:pointer;transition:background .12s,color .12s;border:1px solid transparent}
.etk a:hover span{background:var(--green);color:#04110a;border-color:var(--green)}
.alt{font-size:11px;color:var(--gray);margin-top:auto;display:flex;gap:8px;
font-family:'Roboto Mono',monospace;flex-wrap:wrap}
.alt a{text-decoration:none;color:inherit}
.alt a:hover span{color:var(--light);text-decoration:underline}
.muzik{display:flex;align-items:center;gap:13px;background:var(--card);
border:1px solid var(--line);border-radius:11px;padding:13px 15px}
.muzik .no{font-family:'Roboto Mono',monospace;color:var(--dark2);font-size:13px;
font-weight:700;min-width:26px}
.muzik .bilgi{flex:1;min-width:0}
.muzik .bt{font-size:14px;font-weight:600;margin-bottom:3px;white-space:nowrap;
overflow:hidden;text-overflow:ellipsis;color:var(--text);display:block;text-decoration:none}
.muzik .bt:hover{color:var(--light)}
.muzik audio{width:100%;height:30px;margin-top:6px}
.liste{display:flex;flex-direction:column;gap:9px;padding-bottom:60px}
.bos{text-align:center;padding:80px 20px;color:var(--gray)}
.bos b{display:block;font-size:17px;color:var(--text);margin-bottom:8px}
.sayfa{display:flex;gap:10px;justify-content:center;padding:12px 0 50px;
font-family:'Roboto Mono',monospace;font-size:13px}
.sayfa a,.sayfa span{padding:9px 15px;border:1px solid var(--line);border-radius:8px}
.sayfa .on{background:var(--dark);color:var(--light);border-color:var(--dark2)}
footer{border-top:1px solid var(--line);padding:26px 0;font-size:12px;color:var(--gray);
font-family:'Roboto Mono',monospace;line-height:1.8}
footer a{color:var(--light)}
"""


def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def kart_gorsel(k):
    # Etiketler TIKLANABILIR: ?q=<etiket> ile o etikete arama acar.
    etk = "".join(
        f'<a href="?q={quote(t)}"><span>{esc(t)}</span></a>'
        for t in k["etiketler"][:5])
    yon = "dikey" if k["tur"] == "dikey" else ""
    boyut = f'{k["en"]}&times;{k["boy"]}' if k["en"] else ""
    return f'''<article class="kart {yon}">
<a href="{esc(k['url'])}" target="_blank"><div class="res">
<img src="{esc(k['url'])}" alt="{esc(k['baslik'])}" loading="lazy"></div></a>
<div class="govde"><a href="?q={quote(k['baslik'])}" class="ad">{esc(k['baslik'])}</a>
<div class="etk">{etk}</div>
<div class="alt"><span>{esc(k['tur'])}</span><span>{boyut}</span></div></div>
</article>'''


def kart_muzik(k):
    etk = "".join(
        f'<a href="?q={quote(t)}&tip=muzik"><span>{esc(t)}</span></a>'
        for t in k["etiketler"][:4])
    return f'''<article class="muzik">
<div class="no">{int(k.get('puan') or 0)}</div>
<div class="bilgi"><a href="?q={quote(k['baslik'])}&tip=muzik" class="bt">{esc(k['baslik'])}</a>
<div class="etk">{etk}</div>
<div class="alt" style="margin-top:6px">
<a href="?q={quote(k.get('tur') or '')}&tip=muzik"><span>{esc(k.get('tur'))}</span></a>
<span>{esc(k.get('sure'))}</span>
<span>{esc(k.get('bpm'))} bpm</span></div>
<audio controls preload="none" src="{esc(k['url'])}"></audio></div>
</article>'''


def sayfa_uret(q, tip, yon, sayfa, kayitlar, toplam):
    gorseller, muzikler = veri()
    muzik_say = len(muzikler)
    dikey_say = sum(1 for g in gorseller if g["tur"] == "dikey")
    yatay_say = sum(1 for g in gorseller if g["tur"] == "yatay")

    def nav_lnk(ad, t, y="", aktif=False):
        p = f"?q={quote(q)}" if q else "?"
        if t:
            p += ("&" if "?" in p else "") + f"tip={t}"
        if y:
            p += f"&yon={y}"
        return f'<a href="{p}" class="{"on" if aktif else ""}">{ad}</a>'

    navhtml = (nav_lnk("Tümü", "", aktif=(not tip and not yon))
               + nav_lnk(f"Görseller {dikey_say + yatay_say}", "gorsel", aktif=(tip == "gorsel" and not yon))
               + nav_lnk(f"Dikey {dikey_say}", "gorsel", "dikey", aktif=(yon == "dikey"))
               + nav_lnk(f"Yatay {yatay_say}", "gorsel", "yatay", aktif=(yon == "yatay"))
               + nav_lnk(f"Müzik {muzik_say}", "muzik", aktif=(tip == "muzik")))

    # Karışık liste olabilir (görsel + müzik aynı sayfada) → her kaydı kendi
    # kart tipiyle üret. Tek tür varsa da doğru ızgara/liste kabı kullanılır.
    if not kayitlar:
        icerik = (f'<div class="bos"><b>Sonuç bulunamadı</b>'
                  f'"{esc(q)}" için kayıt yok. Farklı bir kelime dene.</div>')
    elif all(k["tip"] == "muzik" for k in kayitlar):
        icerik = '<div class="liste">' + "".join(kart_muzik(k) for k in kayitlar) + "</div>"
    elif all(k["tip"] == "gorsel" for k in kayitlar):
        icerik = '<div class="izgara">' + "".join(kart_gorsel(k) for k in kayitlar) + "</div>"
    else:
        # KARIŞIK: görseller ızgarada, müzikler altında liste halinde
        gors = [k for k in kayitlar if k["tip"] == "gorsel"]
        muz = [k for k in kayitlar if k["tip"] == "muzik"]
        icerik = '<div class="izgara">' + "".join(kart_gorsel(k) for k in gors) + "</div>"
        if muz:
            icerik += ('<div style="padding:18px 0 10px;font-family:\'Roboto Mono\',monospace;'
                       'font-size:13px;color:#97a69d">♪ müzik</div>'
                       '<div class="liste">' + "".join(kart_muzik(k) for k in muz) + "</div>")

    # sayfalama
    sayfa_html = ""
    if toplam > SAYFA_BOYUT:
        toplam_s = (toplam + SAYFA_BOYUT - 1) // SAYFA_BOYUT
        parca = []
        for i in range(1, toplam_s + 1):
            if i > 3 and i < toplam_s - 1 and abs(i - sayfa) > 2:
                if i == 4:
                    parca.append("<span>…</span>")
                continue
            p = f"?q={quote(q)}&sayfa={i}"
            if tip:
                p += f"&tip={tip}"
            if yon:
                p += f"&yon={yon}"
            if i == sayfa:
                parca.append(f'<span class="on">{i}</span>')
            else:
                parca.append(f'<a href="{p}">{i}</a>')
        sayfa_html = '<div class="sayfa">' + "".join(parca) + "</div>"

    return f'''<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(q) + " — " if q else ""}Kodmoz Kütüphane</title>
<meta name="description" content="Kodmoz medya kütüphanesi: {dikey_say + yatay_say} fotoğraf ve {muzik_say} müzik, etiketli ve aranabilir.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Roboto+Mono:wght@400;600;700&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<header><div class="wrap" style="display:flex;align-items:center;gap:16px;flex-wrap:wrap">
<div><div class="logo"><div class="mono"><span>H</span></div>library.kodmoz</div>
<h1>medya kütüphanesi</h1></div>
<nav>{navhtml}</nav></div></header>
<div class="wrap">
<div class="arama-kutu"><form method="get">
<input type="search" name="q" value="{esc(q)}" placeholder="Etiket, konu veya başlık ara — örn: gün batımı, tilki, sakin piyano, kod" autofocus>
{'<input type="hidden" name="tip" value="' + esc(tip) + '">' if tip else ''}
{'<input type="hidden" name="yon" value="' + esc(yon) + '">' if yon else ''}
<button type="submit">Ara</button></form></div>
<div class="istat">
<span><b>{toplam}</b> sonuç</span>
<span><b>{dikey_say + yatay_say}</b> görsel</span>
<span><b>{muzik_say}</b> müzik</span>
<span>müzik: CC BY 4.0 · Kevin MacLeod</span></div>
{icerik}{sayfa_html}
<footer>Kodmoz Medya Kütüphanesi &middot; {dikey_say + yatay_say} görsel + {muzik_say} müzik<br>
Müzikler <a href="https://incompetech.com" target="_blank" rel="noopener">Kevin MacLeod</a>
tarafından <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a> ile lisanslanmıştır.<br>
Görseller Kodmoz tarafından üretilmiştir &middot; <a href="/api/istatistik">API</a></footer>
</div></body></html>'''


# --- HTTP ---------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "KodmozLibrary/1.0"

    def log_message(self, fmt, *a):
        pass

    def _gonder(self, kod, govde, ctype="text/html; charset=utf-8", ek=None):
        self.send_response(kod)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "public, max-age=3600")
        for k, v in (ek or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(govde)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, veri, kod=200):
        self._gonder(kod, json.dumps(veri, ensure_ascii=False).encode("utf-8"),
                     "application/json; charset=utf-8")

    def _medya(self, yol):
        """Statik dosya + Range desteği (müzik önizleme)."""
        if not os.path.isfile(yol):
            self._gonder(404, b"bulunamadi", "text/plain; charset=utf-8")
            return
        boyut = os.path.getsize(yol)
        ctype = mimetypes.guess_type(yol)[0] or "application/octet-stream"
        aralik = self.headers.get("Range")
        if aralik:
            m = re.match(r"bytes=(\d*)-(\d*)", aralik)
            if m:
                bas = int(m.group(1)) if m.group(1) else 0
                son = int(m.group(2)) if m.group(2) else boyut - 1
                son = min(son, boyut - 1)
                if bas > son or bas >= boyut:
                    self._gonder(416, b"", ctype, {"Content-Range": f"bytes */{boyut}"})
                    return
                uzunluk = son - bas + 1
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(uzunluk))
                self.send_header("Content-Range", f"bytes {bas}-{son}/{boyut}")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                try:
                    with open(yol, "rb") as f:
                        f.seek(bas)
                        kalan = uzunluk
                        while kalan > 0:
                            parca = f.read(min(65536, kalan))
                            if not parca:
                                break
                            self.wfile.write(parca)
                            kalan -= len(parca)
                except (BrokenPipeError, ConnectionResetError):
                    pass
                return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(boyut))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        try:
            with open(yol, "rb") as f:
                while True:
                    parca = f.read(65536)
                    if not parca:
                        break
                    self.wfile.write(parca)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        u = urlparse(self.path)
        yol = unquote(u.path)
        qs = parse_qs(u.query)

        if yol == "/health":
            self._gonder(200, b"OK", "text/plain; charset=utf-8")
            return

        if yol.startswith("/media/gorsel/"):
            rel = yol[len("/media/gorsel/"):]
            if ".." in rel:                       # path traversal koruması
                self._gonder(400, b"gecersiz", "text/plain; charset=utf-8")
                return
            self._medya(os.path.join(GORSEL_KOK, rel))
            return

        if yol.startswith("/media/muzik/"):
            rel = yol[len("/media/muzik/"):]
            if ".." in rel:
                self._gonder(400, b"gecersiz", "text/plain; charset=utf-8")
                return
            self._medya(os.path.join(MUZIK_KOK, rel))
            return

        if yol == "/api/istatistik":
            g, m = veri()
            self._json({
                "gorsel": len(g), "muzik": len(m),
                "dikey": sum(1 for x in g if x["tur"] == "dikey"),
                "yatay": sum(1 for x in g if x["tur"] == "yatay"),
            })
            return

        if yol == "/api/ara":
            q = (qs.get("q") or [""])[0]
            tip = (qs.get("tip") or [""])[0]
            yon = (qs.get("yon") or [""])[0]
            try:
                sf = max(1, int((qs.get("sayfa") or ["1"])[0]))
            except ValueError:
                sf = 1
            kayitlar, toplam = ara(q, tip, yon, sf)
            self._json({"toplam": toplam, "sayfa": sf,
                        "kayitlar": [{k2: v for k2, v in k.items() if k2 != "aranan"}
                                     for k in kayitlar]})
            return

        # ana sayfa
        q = (qs.get("q") or [""])[0]
        tip = (qs.get("tip") or [""])[0]
        yon = (qs.get("yon") or [""])[0]
        try:
            sf = max(1, int((qs.get("sayfa") or ["1"])[0]))
        except ValueError:
            sf = 1
        kayitlar, toplam = ara(q, tip, yon, sf)
        self._gonder(200, sayfa_uret(q, tip, yon, sf, kayitlar, toplam).encode("utf-8"))


def main():
    print(f"Kodmoz Kutuphane :{PORT} — veri yukleniyor...", flush=True)
    g, m = veri()
    print(f"  gorsel: {len(g)}  muzik: {len(m)}", flush=True)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"  hazir: http://0.0.0.0:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
