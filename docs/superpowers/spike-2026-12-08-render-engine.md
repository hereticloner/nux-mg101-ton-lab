# Spike Raporu — Render Motoru (Faz 0, 2026-12-08)

Amaç: Sunucu render motorunun amfi çıkarım yolunu ve Pedalboard performansını ölçmek.
Tasarım: `docs/superpowers/specs/2026-12-08-hybrid-render-engine-design.md`.

## Ölçümler

### Pedalboard (sunucu, python:3.12-slim + libatomic1)

- Kurulum: `pip install pedalboard` (Debian glibc gerekli; Alpine/musl'da tekerlek yok). `libatomic1` apt paketi şart.
- 10 sn'lik sentetik sinyal, zincir: Compressor → Distortion → Reverb → Limiter → **0,04 sn render**, tepe bellek **50 MB**. Gerçek zamanlıdan ~250 kat hızlı.

### Amfi çıkarımı: Node'da WASM offline (kazanan yol)

- Aynı motor tarayıcıda koşan `neural-amp-modeler-wasm@3.3.0` (NAM core v0.5.4). Node'da `createNamEngine` fabrikası worklet dosyasından export edilmediği için spike'ta dosyaya `export default createNamEngine;` eklenip dinamik import edildi; `AudioWorkletProcessor`/`registerProcessor` stub'landı.
- Demo capture `jcm.nam` + 10 sn clean DI (48 kHz): **2,41 sn render** (~4x gerçek zaman), loudness bilgisi okundu (-20,27), çıktı RMS -19,5 dB / pik -9,1 dB — sinyal sağlıklı.
- 45 sn bölüm tahmini: ~11 sn çıkarım. Asenkron job için kabul edilebilir.

### Elenen yollar

- **NAM VST3 (resmi eklenti):** Linux VST3 yok (yalnız LV2, başka yazarın); Pedalboard LV2 yükleyemez.
- **Tone3000 eklentisi:** Linux x64 tar.gz mevcut ama model seçimi başsız (headless) otomasyonu belirsiz; Node yolu varken gereksiz.
- **Torch'lu Python NAM:** ağır bağımlılık; Node WASM aynı çekirdeği verirken gerek yok.
- **Native C++ derleme:** gereksiz karmaşıklık; WASM çıkarımı aynı sonucu veriyor.

## Karar

- Amfi: **Node WASM offline render** (üretim betiği `backend/nam_render.mjs`; imaja Node binary'si çok-aşamalı kopyalanır, paket sürümü frontend ile aynı pinlenir: 3.3.0).
- Efektler/Kabin: **Pedalboard** (imaja pip + `libatomic1`).
- 45 sn'lik bölüm tahmini toplam süre: ~11 sn çıkarım + <1 sn Pedalboard. Bellek: Pedalboard tarafı 50 MB, Node tarafı WASM heap ile sınırlı; mevcut 512 MB limiti muhtemelen yeterli, Task 6'da ölçülecek.

## Kapı kararı

**GEÇTİ.** Çıkarım yolu belli, sayılar kabul edilebilir. Faz 1 görevleri (capture eşlemesi, render zinciri, job, UI) bu yolla ilerleyebilir.
