# MG-101 Ton Lab — Hızlı DI Önizleme Tasarımı

Tarih: 2026-12-07 · Karar: DI-only, otomatik DI seçimi · Durum: onay bekliyor  
Bu doküman, `2026-12-06-mg101-preview-accuracy-design.md` içindeki önizleme kapsamını
günceller. Ton üretimi, renderer ve `.mg101patch` yolu değişmez.

## Neden

Kullanıcı LLM tonunu QuickTone'a import etmeden önce hızlıca duymak istiyor. Canlı
gitar çalmak bu akışta istenmiyor; kullanıcı tonu zaten cihaza import edip gitarıyla
deniyor. Önizlemenin işi, aynı standart DI kayıtlarıyla "bu ton kaba olarak nasıl
duyuluyor?" sorusuna hızlı cevap vermek.

Bugünkü sorunlar:

- Zincir modunda girdi her zaman thrash DI; basit mod `live={false}` olduğu için tek
  dinleme kaynağı hazır DI'lar ve seçimleri tonla ilişkisiz.
- Amfi gain/EQ/level knob'ları önizlemede duyulmuyor.
- 25 amfi 7 demo NAM capture'a, 27 kabin 4 demo IR'a eşleniyor.
- Zincir modunda IR seviye normalizasyonu pik değerle yapıldığı için model/IR
  değişiminde seviye atlıyor.
- Ton üretimi sonrası önizleme ayrı ve karışık; iki mod, iki oynatıcı var.

## Amaçlar

- Ton üretildikten sonra tek bakışta önizlemeyi açıp tek tıkla duymak.
- Uygun DI'ı otomatik seçmek; kullanıcı isterse aynı panelden anında değiştirmek.
- Aynı DI ile tüm tonları karşılaştırılabilir hâle getirmek.
- Amfi knob'larına duyulur karşılık vermek; capture farkını seviye atlamadan
  göstermek.
- Gate dahil tüm blokları yaklaşık duymak; MG-101 birebir DSP iddiasında bulunmamak.

## Amaç dışı

- Canlı gitar/mikrofon girişi.
- Sunucu taraflı ses render'ı.
- Cihaza MIDI/QuickTone yazma.
- MG-101'in birebir DSP modellemesi.
- Kullanıcının gitarı ve manyetikleriyle birebir tepki.

## Anti-amaçlar

- Önizlemeyi ikinci bir ton editörüne çevirmek.
- Dinlemeden kütüphane büyütme projesine girmek.
- Çalışan ton üretimi ve indirme akışını bozmak.

## Kısıtlar

- NAM yalnız A2 `SlimmableContainer` destekler; eski dosya reddedilir.
- AudioWorklet güvenli bağlam ister; önizleme HTTPS'te çalışır.
- Backend, renderer, katalog ve Docker dosyaları değişmez.
- Varlık lisansları/atıfları korunur; demo dışı capture/IR eklenirken lisans
  kontrol edilir.
- Değer skalasının cihazda 0-100 olduğu hâlâ tam doğrulanmadı; önizleme eşlemesi
  katalog aralıklarıyla yapılır.

## Yaklaşımlar

1. **T3kPlayer + otomatik DI.** En hızlı; fakat amfi knob'ları ve efektler sesi
   değiştirmez. Yalnız geçici yama olur.
2. **DI-only custom önizleme motoru (seçilen).** Mevcut `audioChain` çekirdeği
   tek modda toplanır; otomatik DI, amfi telafi katmanı, doğru seviye zinciri ve
   daha iyi varlık eşlemesi eklenir. Canlı giriş yoktur.
3. **Sunucu render.** Karşılaştırma tutarlı olur ama knob'larla canlı oynama ve
   hızlı iteration kaybolur; hosting yükü artar. Şimdilik reddedildi.

## Otomatik DI seçimi

Saf fonksiyon: `selectDi(tone, promptHint) -> { key, reason }`.  
`promptHint`, son üretimde kullanılan prompt ve varsa YouTube başlığıdır. Panel
bunu "Lead seçildi — promptta lead" gibi gösterir; kullanıcı Clean/Crunch/Metal/Lead
çiplerinden anında override eder. Override, aynı ton açıkken korunur; yeni
üretim/açılan ton seçimini sıfırlar.

Öncelik sırası:

1. **Açık metin sinyali:** prompt/YouTube başlığı/ton adı içinde `lead`, `solo`,
   `melodi` → `lead`; `clean`, `jazz`, `ambient`, `ballad` → `clean`;
   `metal`, `thrash`, `palm`, `dj`, `riff` → `metal`; `crunch`, `blues`, `rock`,
   `brit`, `country` → `crunch`.
2. **Amfi gain'i:** katalog aralığında normalize edilir; ≤35 `clean`, 36-64
   `crunch`, ≥65 `metal`.
3. **Amfi ailesi:** clean aileleri (JAZZ CLEAN, DELUXE RVB, TWIN RVB, SUPER RVB,
   VIBRO KING, TWEEDY) metale çıkamaz; high-gain aileleri (SLO 100, FIREMAN HBE,
   DUAL RECT, DIE VH4, BRIT 2000, UBER HIGAIN) clean'e inemez.
4. Belirsizlikte `crunch` varsayılanıdır.

> Kararım: gain her knob değişiminde DI'ı değiştirmez; seçim üretim/ton açılışı ve
> amfi model değişiminde güncellenir. Oynarken DI'ın aniden değişmesi dinlemeyi bozar.

Mevcut DI'lar: `clean.di` Jazz Hop (12,25 sn), `lead.di` Hammer Lead (16,69 sn),
`thrash.di` Fast Thrash (17,75 sn). Crunch için paket demo DI'larından bir kayıt
seçilip self-host edilir; ikinci metal/lead kayıtları dinleme sonrası eklenebilir.

## Motor tasarımı

Tek panel, `NamEngine.attach(ctx)` ile tek AudioContext ve tek graph:

`DI → giriş kazancı → GATE → CMP → EFX(profil) → NAM amfi → CAB IR → amfi EQ telafisi → EQ → MOD → DLY → RVB → limiter → master → metre/çıkış`

Kesin çeviri kararları:

- **GATE:** küçük AudioWorklet; sens → threshold, decay → release/hold.
- **CMP:** `DynamicsCompressorNode` + uygulanan makeup gain.
- **EFX:** model ailesine göre profil: TS (orta frekans tepeciği), blues/low-gain,
  high-gain dist, fuzz, clean boost. Tek genel tanh eğrisi her pedala uygulanmaz.
- **AMP gain:** NAM öncesi ±10 dB giriş trim'i; capture zaten doygunsa etki sınırlı
  kalır ve not edilir.
- **AMP EQ:** bass/middle/treble/pres/bright/cut/tone, NAM sonrası yaklaşık
  shelf/peaking filtreleriyle karşılanır. Parametre aralıkları katalogdan
  alınır; `bright` gibi 0-1 parametreler özellikle zorlanmaz.
- **CAB:** Convolver öncesi band-içi (100 Hz-5 kHz) IR kazanç ölçümü; pik
  normalizasyonu bırakılır. `level_db`, `low_cut_hz`, `high_cut_hz` katalog
  formüllerinden dB/Hz'e çevrilir.
- **EQ:** katalog frekans etiketlerinden biquad bankası; 50 = 0 dB.
- **MOD:** chorus, vibrato/detune, flanger, phaser, tremolo, rotary aileleri;
  pitch/harmony ilk sürümde chorus'a düşmez, "desteklenmiyor" notuyla bypass olur.
- **DLY:** ton BPM'inden türetilen süre; knob oranın kabaca konumunu belirler,
  feedback/mix/tone ayrı uygulanır.
- **RVB:** room/hall/plate/spring için gerçek impulse dosyaları; shimmer ilk
  sürümde yaklaşık pitch katmanıyla veya bypass notuyla.
- **Seviye:** DI RMS'e göre giriş kalibrasyonu, model loudness bilgisi, IR band-içi
  kazanç, çıkışta limiter ve metre. Hedef: amfi/IR değişiminde kabaca ±3 dB içinde
  kalmak.

## Varlık planı

- Faz 0 dinleme spike'ı: DELUXE RVB/JAZZ CLEAN ve BRIT 800 için mevcut capture'larla
  knob telafisi, otomatik DI ve seviye eşitliği kanıtlanır.
- Faz 1: crunch DI eklenir; reverb impulse dosyaları eklenir; gate çalışır.
- Faz 2: amfi başına capture kalitesi ve IR eşlemeleri kullanıcı dinlemesiyle
  daraltılır. Lisansı belirsiz üçüncü parti capture toplu gömülmez.
- Kullanıcı `.nam/.ir` yükleme ve kalıcı eşleme (IndexedDB), çekirdek dinleme
  kanıtlandıktan sonra eklenir.

## Arayüz

- Üretim başarısında önizleme paneli otomatik açılır (ses otomatik başlamaz).
- Panelde seçili DI adı, seçim nedeni, override çipleri, play/pause, amfi
  bypass, master volume, input/output metreleri ve yaklaşık etiketi görünür.
- Basit/Zincir iki modu kaldırılır; `T3kPlayer` önizlemeden çıkarılır.
- Katalog/prompt bilgisi panele prop olarak geçer; backend değişmez.

## Test ve doğrulama

- Saf testler: `selectDi` için lead/clean/metal/crunch, gain eşikleri, aile
  sınırları; amfi telafi ve IR kazanç yardımcıları; mevcut chain eşleme testleri.
- Build: `npm run build` ve `npm test` yeşil.
- Dinleme kapısı kullanıcıda: Charon lead, clean ve metal tonlarında önizleme →
  import karşılaştırması. Sentetik testler sesin doğru olduğunu kanıtlamaz.
- Kabul: üretimden sonra doğru DI varsayılan gelir; tek tıkla duyulur; amfi
  gain/EQ değişimi duyulur; model/IR değişiminde seviye atlamaz.

## Riskler

- Capture'ların MG-101 modellerine benzeyip benzemediği lisanslı varlık seçimine
  ve kullanıcının kulağına bağlıdır.
- NAM öncesi gain trim'i, capture zaten doygunsa gain knob'unu az duyurur.
- Telefonda NAM + convolver + gate CPU'yu zorlayabilir; masaüstü öncelikli kabul
  edilir.
- DI seçimi sezgiseldir; yanlış seçimde override çipleri kurtarır.
