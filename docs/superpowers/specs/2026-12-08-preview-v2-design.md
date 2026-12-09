# MG-101 Ton Lab — Preview v2 Tasarımı

Tarih: 2026-12-08 · Durum: kullanıcı onayladı (`Başla`) · Önceki: `2026-12-08-hybrid-render-engine-design.md`, `2026-12-06-mg101-preview-accuracy-design.md`

## Karar ve kapsam

Mevcut hibrit korunur. NAM WASM çekirdeği, Web Audio önizlemesi, Pedalboard/numpy sunucu render'ı, jobs ve cache yeniden yazılmaz. Preview v2 dört hatayı giderir: iki ayrı parametre portu, tanımsız gain staging, iki ayrı varlık eşlemesi ve ölçülmeyen tarayıcı–sunucu farkı.

Amaç MG-101 DSP'sini birebir taklit etmek değildir. Cihaz bağlı olmadığından cihaz doğruluğu veya loopback kalibrasyonu iddia edilmez. Yeni ağır bağımlılık eklenmez.

## Mimari

`POST /api/preview-spec`, tone + mevcut katalogdan sürümlü canonical PreviewSpec üretir:

- `version`: sözleşme sürümü (`preview-v1`)
- `chain`: normalize gate/CMP/EFX/AMP/CAB/EQ/MOD/DLY/RVB/master parametreleri
- `assets`: capture ve kabin IR kimliği, tarayıcı URL'si, varlık durumu ve metadata
- `warnings`: approximate/unsupported/fallback bilgileri

`backend/preview_spec.py` tek tone→parametre üreticisidir. `render_engine.py` DSP'ye odaklanır. Tarayıcı `chainMap.js` yerine aynı spec'i tüketir; eski yerel zincir bir sürürlük `?preview=v1` geri dönüş yolu olarak kalır.

Aynı spec zorunludur; tam zincirde sample-null parite hedeflenmez. NAM-only null, statik bloklarda seviye/spektrum, dinamik bloklarda zarf ve zamanlama karşılaştırılır.

## Gain staging

- DI render sırasında RMS hedefine normalize edilmez; DI'ya ait sabit trim ayrıdır.
- Kullanıcının amp gain'i (`inputGainDb`) capture kalibrasyonundan ayrıdır.
- NAM loudness metadata telafisi yalnız bir kez uygulanır; WASM davranışı ölçülmeden ek output trim yazılmaz.
- Çıktı render-başına aynı RMS/LUFS'e normalize edilmez. Limiter yalnız güvenliktir.
- DI, NAM giriş/çıkış ve master RMS/peak ölçümleri raporlanır.

Pedalboard'ın dosya IR'larında kullandığı JUCE normalizasyonu ayrıca ters çevrilir; aksi halde IR enerjisine bağlı olarak onlarca dB seviye kaybı oluşur. Baseline'da `room.ir` için ölçülen kayıp yaklaşık 45,6 dB idi.

## Varlıklar ve IR

Tek registry amp/cab eşlemelerini, dosya adlarını, capture gear type ve fallback durumunu taşır. Bilinmeyen modelin sessizce JCM/Mesa'ya düşmesi kullanıcıdan gizlenmez. `amp_cab` capture'da ikinci kabin uygulanmaz.

IR gain değerleri hazırlık aşamasında içerik hash'iyle üretilir. Orijinal IR korunur; Eminence IR'daki 37 ms, dijital sessizlik/akustik varış ayrımı yapılmadan kırpılmaz. Tone3000 dosyalarının tarayıcıya servis edilmesi lisans doğrulamasına bağlıdır.

## Test ve kulak kapısı

- Canonical spec ve varlık seçimi için sözleşme testleri
- NAM-only gecikme hizalı null (başlangıç hedefi: artık ≤ −45 dB, korelasyon ≥ 0,999; baseline sonrası kesinleşir)
- Statik zincirde RMS/spektrum; delay/LFO/reverb'de zamanlama ve zarf
- NaN, boş çıktı ve kırpma yok; mevcut testler yeşil
- Aynı DI/capture/IR ve seviye eşitlenmiş yalın NAM+kabin referansıyla kullanıcı ABX/kulak kapısı

Tam zincirde Web Audio ile Pedalboard/numpy algoritmaları farklı olduğundan null testi kullanılmaz.

## Geri dönüş

`?preview=v1` eski tarayıcı yolunu bir sürüm korur. Cache anahtarı spec sürümü ve varlık hash'i içerir. Veritabanı şema değişikliği yoktur. Sunucu değişiklikleri additive'dir; önceki kod ve varlıklar korunur.

## Ruling: 7C

README ve mevcut renderer, 7C'nin bir dosya formatı değil QuickTone'daki scratch slot olduğunu gösterir. Bu nedenle önceki plandaki “7C binary parser” fazı uygulanmaz. Mevcut `.mg101patch` dosyasını uygulamaya geri içe aktarma isteniyorsa ayrı format/örnek dosya analizi gerekir; core Preview v2'yi bloklamaz.
