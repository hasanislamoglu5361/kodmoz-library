# Kodmoz Library

**🔗 Canlı site: [library.kodmoz.com](https://library.kodmoz.com)**

Kodmoz'un medya kütüphanesi — **1.152 fotoğraf** ve **646 müzik parçası**, hepsi etiketli ve aranabilir. Tek bir Python dosyası, sıfır harici bağımlılık.

![Python](https://img.shields.io/badge/python-3.12-blue) ![Bağımlılık](https://img.shields.io/badge/bağımlılık-sıfır-22c55e) ![Lisans](https://img.shields.io/badge/müzik-CC%20BY%204.0-lightgrey)

---

## Ne yapar

| Özellik | Detay |
|---|---|
| **Görsel arşivi** | 646 dikey (1080×1920) + 506 yatay (1280×720) |
| **Müzik arşivi** | 646 parça, CC BY 4.0 (Kevin MacLeod) |
| **Arama** | Etiket, konu, kavram, başlık, tür, ruh hali — Türkçe |
| **Tıklanabilir etiketler** | Etikete tıkla → o etiketle arama açılır |
| **Filtreler** | Görsel/müzik, dikey/yatay |
| **Ses çalar** | Tarayıcıda önizleme, HTTP Range desteğiyle |

## Hızlı başlangıç

```bash
# Veri dizinlerini ayarla (INDEX.json + medya dosyaları)
export GORSEL_KOK=/yol/gorsel-arsivi
export MUZIK_KOK=/yol/muzik-kutuphane

python3 app.py
# → http://0.0.0.0:8080
```

Veri yoksa da çalışır — boş kütüphane gösterir.

## API

```bash
# İstatistik
curl https://library.kodmoz.com/api/istatistik
# {"gorsel": 1152, "muzik": 646, "dikey": 646, "yatay": 506}

# Arama (JSON)
curl "https://library.kodmoz.com/api/ara?q=gun+batimi"
curl "https://library.kodmoz.com/api/ara?q=piyano&tip=muzik"
curl "https://library.kodmoz.com/api/ara?q=deniz&tip=gorsel&yon=yatay&sayfa=2"
```

Parametreler: `q` (sorgu), `tip` (`gorsel`/`muzik`), `yon` (`dikey`/`yatay`), `sayfa`.

## Arama davranışı

```
"gun batimi"   → 49 sonuç   (AND: her iki kelime de eşleşmeli)
"kod"          → 25 sonuç   ("kodmoz" ile karışmaz — kelime sınırı)
"dijital iletişim" → 1 sonuç (çok kelimeli etiketler çalışır)
```

Puanlama: başlık (10) > etiket (7) > kavram (5) > tür (4) > serbest metin (2).

**Kritik detay:** `\b<kelime>\b` — her iki uçta da kelime sınırı. Sadece `\b<kelime>` yetmez, çünkü `\bkod` deseni `kodmoz` ile eşleşir ve her görselde marka etiketi olarak bulunduğundan **tüm arşivi döndürür**.

## Veri formatı

`INDEX.json` iki farklı şema kullanır (arşivleyicilerin çıktısı):

**Görseller** — hash anahtarlı sözlük:
```json
{
  "791958cc6287b472": {
    "dosya": "dikey/gun-batimi-v1_abc123.png",
    "tur": "dikey", "en": 1080, "boy": 1920,
    "etiketler": ["gün batımı", "dağ", "gökyüzü"],
    "kavramlar": ["doğa", "manzara"],
    "konu": "Gün batımı"
  }
}
```

**Müzik** — dosya adı anahtarlı sözlük:
```json
{
  "The Britons.mp3": {
    "baslik": "The Britons", "tur": "Soundtrack",
    "ruh": "Ren Faire, Medieval", "bpm": "180", "sure": "00:05:07",
    "lisans": "CC BY 4.0", "var": true,
    "etiketler": ["medieval", "davul", "hızlı tempo"]
  }
}
```

`var: false` olan parçalar listelenmez (katalogda kayıtlı ama diskte yok).

## Dağıtım

k3s üzerinde çalışır — `python:3.12-slim` imajı + `hostPath` mount (medya kopyalanmaz, 7,4 GB yerinde kalır).

```yaml
# Özet: pod turna düğümüne sabitlenir, 3 hostPath bağlanır
nodeSelector: {kubernetes.io/hostname: turna}
volumes:
  - /home/ben/kodmoz/ops/library          → /app        (kod)
  - /home/ben/kodmoz/ops/kisisel/gorsel-arsivi → /data/gorsel
  - /home/ben/kodmoz/ops/muzik-kutuphane  → /data/muzik
```

Manifest: `ops/manifests/library.yaml` · Traefik IngressRoute + Cloudflare Tunnel.

## Tasarım

Kodmoz görsel kimliği: `#07110b` zemin, `#22c55e` vurgu, `#86efac` açık ton, `#14532d`/`#166534` koyu yeşiller. Roboto Mono + Inter. H monogram (45° döndürülmüş).

## Lisans

- **Kod**: MIT
- **Müzik**: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) — [Kevin MacLeod](https://incompetech.com), atıf korunmalıdır
- **Görseller**: Kodmoz tarafından üretilmiştir
