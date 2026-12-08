# MG-101 Ton Lab — Önizleme Doğruluğu (Hibrit) Tasarımı

Tarih: 2026-12-06 · Karar: yaklaşım 3 (hibrit) · Durum: onay bekliyor

## Neden

Kullanıcı ton üretimini beğeniyor; asıl eksik, indirmeden önce duyduğunun tona
benzememesi. Bugünkü önizleme yalnız NAM amfi + kabin IR çalıyor: TS/EFX, EQ, mod,
delay ve reverb yok, 25 amfi 7 capture'a eşleniyor. "Yanlış duyma"nın iki ayrı
sebebi var: eksik efektler ve kaba amfi eşlemesi.

## Amaçlar

- Önizlemede tonun **tüm bloklarını** (gate hariç, bkz. aşağıda) yaklaşık duymak.
- Kullanıcı kendi `.nam` / `.ir` dosyasını tarayıcıdan yükleyip eşlenen modelle
  A/B karşılaştırabilsin; dosya sunucuya gitmesin.
- Mevcut basit önizleme bozulmadan kalsın; yeni zincir isteğe bağlı açılsın.

## Amaç dışı

- MG-101'in birebir DSP'si; efektler yaklaşık olacak ve öyle etiketlenecek.
- Sunucu tarafı ses render'ı, MIDI/cihaza yazma (SPEC hard rule 1-2).
- Mikrofon/canlı gitar girişi.
- Kullanıcı dosyalarının kalıcı saklanması (ilk sürümde oturumluk).

## Anti-amaçlar

- Önizlemeyi "MG-101 sesi" diye sunmak.
- Efekt uğruna mevcut çalışan önizlemeyi/üretimi bozmak.
- Yeni bir ağır bağımlılık eklemek (Web Audio ve mevcut NAM paketi yeterli).

## Kısıtlar

- NAM modelleri yalnız A2 `SlimmableContainer`; eski dosya reddedilir.
- AudioWorklet güvenli bağlam ister: önizleme yalnız HTTPS'te (tailnet adresi).
- `T3kPlayer` kendi ses grafiğini yönetir; efekt zinciri için paketin
  `neural-amp-modeler-wasm/engine` API'si (`NamEngine.attach(ctx)` +
  `engine.createNode()`) kullanılır. Bu API README'de doğrulandı.
- Katalog `backend/catalog/effects-catalog.json`: model görünen adları ve knob
  adları orada; eşleme onlardan yapılır.
- Değer skalası (0-100) hâlâ doğrulanmadı; yaklaşık eşleme bundan etkilenir.

## Yaklaşımlar

1. **Tam zincir (Web Audio + mevcut NAM).** En büyük algısal fark, en büyük iş;
   hazır oyuncunun grafiğine erişim gerektirir (engine API ile çözülebilir).
2. **Varlık + eşleme + kendi capture'ın.** Küçük iş, amfi/kabin doğruluğunu
   doğrudan artırır; efektleri duymaz.
3. **Hibrit (seçilen).** Önce 2, sonra 1'in kanıtlanmış çekirdeği: yalnız en çok
   duyulan efektler değil, tüm bloklar için tek bir yaklaşık zincir; ayrı bir
   "zincir önizlemesi" düğmesi arkasında.

## Kararlar (benim çağrılarım)

- **Faz 1 (küçük):** `T3kPlayer` kalır. Eşleme tabloları gözden geçirilir;
  kullanıcı `.nam`/`.ir` dosyası `URL.createObjectURL` ile oynatıcıya verilir;
  A/B düğmesi eşlenen capture ile kullanıcı dosyası arasında geçer (oynatıcı
  `key` ile yeniden bağlanır). Dosyalar oturumluk; adları gösterilir.
- **Faz 2 (zincir):** Yeni `ChainPreview.jsx`, `NamEngine` ile kendi grafiğini
  kurar: DI kaynağı → CMP → EFX → NAM amfi → kabin Convolver → EQ → MOD → DLY →
  RVB → master.
  - **Gate:** DI temiz olduğu için ilk sürümde atlanır; panelde "gate yok" yazar.
    Gerçek gate gerekirse sonra küçük bir AudioWorklet eklenir.
  - **CMP:** `DynamicsCompressorNode`; sensitivity/sustain → threshold, level →
    makeup gain.
  - **EFX:** `WaveShaperNode` (tanh drive) + tone lowpass + output gain; 14 EFX
    modeli tek genel overdrive yaklaşımına eşlenir.
  - **AMP:** NAM node; seçilen capture.
  - **CAB:** `ConvolverNode`; IR enerjisi normalize edilir (paketin kendi
    gain-staging'i engine'de yok).
  - **EQ:** katalogdaki sabit frekanslar (100 Hz … 6.4 kHz) için peaking
    biquad'lar; 50 = 0 dB, 0 = −12 dB, 100 = +12 dB.
  - **MOD:** model adına göre chorus / flanger / phaser / tremolo; eşlenemeyen
    modeller sessizce chorus'a düşer ve panelde not edilir.
  - **DLY:** `DelayNode` + feedback + tone lowpass + wet/dry.
  - **RVB:** prosedürel üretilmiş impulse (üstel azalan gürültü), decay'a göre
    uzunluk; tone lowpass; wet/dry.
  - **Çalma:** DI döngüsü, tek oynat/duraklat, döngü açık varsayılan.
- **Arayüz:** Mevcut "Sesi Önizle" paneli iki mod: `Basit (amfi+kabin)` ve
  `Zincir (yaklaşık)`. Model/IR seçimleri, dosya yükleme ve A/B her iki modda.
- **Test:** Saf eşleme fonksiyonları ayrı `.js` modüllerine alınır ve Node'un
  yerleşik `node --test` ile sınanır; yeni bağımlılık yok. Backend'e dokunulmaz.
- **Etiketleme:** Her yerde "yaklaşık" kalır; efektlerin MG-101 birebir olmadığı
  panelde tek cümleyle yazar.

## Doğrulama

- Faz 1: yerel `.nam`/`.ir` yüklenip çalınabiliyor; A/B geçiş yapıyor; ağa dosya
  gitmiyor; mevcut önizleme çalışıyor; `npm run build` geçiyor.
- Faz 2: aktif her blok duyulabilir fark yaratıyor, bypass blok etkisiz; knob
  duyulabilir parametreyi değiştiriyor; saf eşleme testleri geçiyor; varsayılan
  ayarda kırpma yok; A2 olmayan model ve desteklenmeyen tarayıcı için Türkçe hata.
- Sesli doğrulama kullanıcıda: sentetik testler sesi "kulağa benziyor mu"
  sorusunu kanıtlayamaz.

## Riskler

- Kullanıcı `.nam` dosyası A2 değilse reddedilir; mesaj açık olmalı.
- IR normalizasyonu yanlış yapılırsa seviye atlar.
- Yaklaşık efektler bazı modellerde (özellikle pitch/octave) belirgin şekilde
  ayrışır; eşleme notu gösterilir.
- Telefonda Convolver + NAM CPU'yu zorlayabilir; performans ölçülecek.
