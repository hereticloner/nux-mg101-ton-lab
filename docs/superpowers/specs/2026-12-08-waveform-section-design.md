# MG-101 — Dalga Formundan Bölüm Seçimi + Rol Bazlı Ton Çıkarma Tasarımı

Tarih: 2026-12-08 · Durum: onay bekliyor · Önceki tasarım/plan: `2026-12-08-mg101-song-tone-extraction-design.md` (uygulandı, canlıda)

## Amaç

Kullanıcı, şarkının tamamını dinlemeden ton kestirmek yerine: şarkıyı **dalga formu üzerinde görüp** istediği aralığı seçecek, o aralıktaki **lead veya ritim gitar** rolünü söyleyecek; ton çıkarımı tam o aralıktan yapılacak. İstekler bilerek yavaş ve kota-duyarlı olacak.

## Ölçülen gerçekler (2026-12-08)

- **Kota fotoğrafı yorumu** (AI Studio satırları; sütunlar RPM/TPM/RPD varsayımı): Gemini 3.5 Flash Lite 15 RPM / 250K TPM / **500 RPD**; Gemini 3.8 Flash 5 RPM / 250K TPM / **20 RPD**. Bizim `gemini-3.5-flash` bugün ~8–10 çağrı sonrası 429 verdi — günlük kotası küçük; istek temposu ve toplam sayı yönetimi şart.
- **Flash Lite duymuyor:** aynı 8 sn thrash klibine "temiz bas gitar, distorsiyon yok" dedi (yanlış). Flash aynı klipte doğru karakteri verdi (kirli, ritmik, belirgin distorsiyon; enstrümana "bas" dedi — kusursuz değil). **Varsayılan model `gemini-3.5-flash` kalır.**
- Mevcut hat: URL → iş indirir, otomatik segment seçer (giriş + en gürültülü), dinler, spec üretir. Tam şarkı iş dizininde durur ama atılır; bölüm seçimi ve rol kavramı yoktur.

## Yaklaşımlar

1. **Sunucu taraflı tam indirme + peaks + bölüm job'u (seçilen):** indirilen ses iş dizininde kalır; peaks (0,1 sn çözünürlükte zarf) üretilir; tarayıcı dalga formunu çizer, kullanıcı aralığı sürükleyerek seçer, önizlemeyi dinler; bölüm işi seçili aralığı + rolü sunucuya gönderir. YouTube'da da çalışır.
2. **Yalnız yüklenen dosyada tarayıcıda dalga:** YouTube linkinde çalışmaz (CORS/indirme yok) — yetersiz.
3. **Otomatik segment (mevcut):** kontrol kullanıcıda değil; istek bu değil.

## Tasarım kararları (benim çağrılarım, onayda kilitlenecek)

- **Kota koruması (üç katman):** çağrılar arası en az 15 sn aralık (env `GOOGLE_LISTEN_MIN_INTERVAL_SEC`); günlük yumuşak tavan sayacı (env `GOOGLE_LISTEN_DAILY_CAP`, varsayılan 60 — aşılırsa dinleme atlanır, ton başlık+tarif fallback'iyle üretilir ve uyarı görünür); aynı klibin aynı rolle analizi cache'den (hash) — tekrarlar kotayı harcamaz.
- **Tek bölüm = tek çağrı:** seçili aralık 5–45 sn ile sınırlanır (UI + sunucu clamp); bölüm modunda tek segment gider.
- **Rol promptu:** dinleme talimatına rol odağı eklenir ("yalnızca LEAD gitarı tarif et, ritim gitarını yok say" / tersi); spec turuna da rol işlenir (lead'de delay+gain vurgusu mevcut TONES.md kurallarıyla).
- **İndirme cache'i:** aynı URL ikinci kez indirilmez (`/data/downloads/<hash>/`); bölüm denemeleri ucuzlar.
- **Dalga oynatma:** `<audio>` öğesi işin ses dosyasını çalar; seçim aralığı playhead ile işaretlenir, "seçimi dinle" aralığı çalıp sonda durdurur.

## Kapsam dışı

- Stem ayırma (lead/ritim enstrüman ayrımı modelin kulak yargısına kalır).
- Çoklu bölüm/riff listesi; tek aralık.
- Canlı giriş, sunucu render'ı (mevcut hard rule'lar).

## Açık noktalar

- Günlük tavan varsayılanı 60 (Flash kotası netleştiğinde env'den ayarlanır; 429 ısrarı günlük kotanın küçük olduğunu gösterirse düşürülebilir).
- Rol seçiminden sonra birden çok deneme maliyeti kullanıcıda görünür olacak (analiz özetinde token kullanımı zaten dönüyor).
