# MG-101 — Hibrit Ses Motoru Tasarımı (Sunucu Render)

Tarih: 2026-12-08 · Durum: onay bekliyor · Önceki: `2026-12-08-mg101-song-tone-extraction-design.md`, `2026-12-08-waveform-section-design.md` (ikisi de canlıda)

## Amaç

Önizleme motorunu komple yenileme isteği (kullanıcı, 2026-12-08). Hibrit yaklaşım: **tarayıcı önizlemesi kalır** (canlı knob denemesi, NAM wasm), yanına **sunucu render motoru** gelir: spec aynı zincir tanımıyla sunucuda profesyonel DSP ile WAV'a çevrilir; dinleme ve indirme oradan yapılır. Şarkı bölüm seçimiyle birleşince "seçili aralığı bu tonla render et" doğal hâle gelir.

## Ölçülen gerçekler (araştırma, 2026-12-08)

- Tarayıcı NAM motoru günceldir (Tone3000 forku 2.0.1, NAM core v0.5.4, A2). Sorun motor değil; 7 demo capture + 4 demo IR + elle yazılmış efektler.
- **NAM resmi VST3'ü Linux'ta yok** (Windows/macOS; Linux'ta LV2 var, başka yazarın). Pedalboard LV2 yükleyemez → VST3 yolu Linux sunucuda kapalı.
- **Pedalboard (Spotify, JUCE/C++)**: Linux'ta VST3 host eder, offline render hızlıdır; efektler: Compressor, Limiter, Delay, Reverb, Chorus/Phaser, Convolution, filtreler, Distortion. Sürüm 0.9.x (API oturmuş ama 1.0 değil).
- **AMfi çıkarımı adayları (spike'da seçilecek):**
  1. NAMcore'u native derlemek (Tone3000 wasm reposunun `core/` alt modülü, CMake; Eigen/json bağımlılıkları) → C++ çıkarım, torch yok, hafif. Tarayıcı motoruyla aynı çekirdek (v0.5.4) → tutarlılık en yüksek.
  2. Python `neural-amp-modeler` (torch): kesin çalışır ama ağır (torch tekerleği büyük, CPU çıkarımı yavaş olabilir, bellek limiti aşılır → sidecar gerekir).
  3. Tone3000 eklentisinin Linux VST3'ü (varlığı spike'ta doğrulanacak; varsa en kolayı bu).
- Tone3000 capture lisansı: kullanım ve çıktı yayını serbest, **dosyaların yeniden dağıtımı yasak** → `.nam` dosyaları repo'ya girmez; sunucuda fetch scriptiyle çekilir (`/data/nam-models/`), repo'ya yalnız eşleme tablosu + fetch scripti girer.

## Mimarî

```
spec (tone JSON)
 ├─> tarayıcı: mevcut NAM wasm zinciri (canlı deneme)         [değişmez]
 └─> sunucu render job'u:
     DI (hazır 4 kayıttan veya bölümden)
     → gate (numpy envelope)
     → CMP (Pedalboard Compressor)
     → EFX (Pedalboard Distortion + filtreler; profil tabloları chainMap.js'den taşınır)
     → AMP (NAM çıkarımı: spike yolu; capture = amp eşlemesi, /data/nam-models)
     → CAB (Pedalboard Convolution, IR eşlemesi)
     → EQ (shelf/ladder/peaking filtreler)
     → MOD (Chorus/Phaser) → DLY (Delay, BPM subdivision) → RVB (Reverb/Convolution)
     → Limiter → WAV (48 kHz) → cache + oynatma/indirme
```

- Zincir parametreleri tek kaynaktan: `chainMap.js` mantığı Python'a port edilir (`backend/render_engine.py`), katalog verisi mevcut renderer'dan gelir. Tarayıcı tarafı ileride aynı tabloyu paylaşabilir (şimdilik bağımsız).
- Render asenkron job'dur (mevcut jobs altyapısı), tek eşzamanlı render (kilit), spec+DI hash'iyle cache: aynı ton tekrar render edilmez.
- Kaynak sınırları: spike sonucuna göre mem_limit kararı (native core hafifse mevcut konteyner; torch gerekirse ayrı render servisi/sidecar).

## Kapsam dışı

- Tarayıcı canlı önizlemenin kaldırılması (hibritin parçası olarak kalır).
- Tone3000 dosyalarının repo'ya eklenmesi (lisans).
- Cihaza yazma, canlı gitar girişi (mevcut hard rule'lar).

## Fazlar ve kapılar

- **Faz 0 spike:** amfi çıkarım yolu seçimi (native core derleme denemesi → Tone3000 VST3 kontrolü → torch fallback sırasıyla) + Pedalboard ile 10 sn'lik DI render; süre/bellek ölçümü. Kapı: render süresi ve bellek kabul edilebilir mi?
- **Faz 1:** render_engine + render job'u + uçlar/indir; capture eşleme tablosu + sunucu fetch scripti (en az 6 amfi). Kapı: kullanıcının kulağıyla tarayıcı vs sunucu render karşılaştırması.
- **Faz 2:** bölümden render (dalga formu seçimiyle birleşim), spektrum karşılaştırma halkası (B1).

## Riskler

- Native build zaman alabilir; spike bunu erken gösterir, torch fallback hazırdır.
- Pedalboard 0.9 API kayması: sürüm pinlenir.
- Capture eşlemesi yine tahmin içerir; fark: artık aynı amfinin gerçek capture'ı, demo komşusu değil.
- Sunucu CPU'su render süresini uzatabilir; cache + tekil kilit yükü sınırlar.
