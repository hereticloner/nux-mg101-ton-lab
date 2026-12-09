# MG-101 Ton Lab — UI Geliştirme ve Yeni Özellik Önerileri

Tarih: 2026-12-08 · **Durum: P0 uygulandı ve origin'in evrimleşmiş UI'ına taşındı (2026-12-08 23:38)** — ilk tur stale yerel tabanda yapıldı; ölçümde sunucu/origin kopyasının çok ileride olduğu (SignalRail zincir şeridi, BlockPanel, audioChain önizleme) görüldü, zincir şeridi zaten var olduğu için tekrar edilmedi. Taşınanlar: sticky aksiyon çubuğu, geri-al (son 10 yıkıcı işlem: üret/analiz/sıfırla/aç/indirmede ton değiştirme), knob çift-tık varsayılan + sayı girişi, kütüphane arama/sıralama/favori filtresi, datalist model arama (BlockPanel'e). Doğrulama: frontend 69 test + build yeşil (yerel); backend testleri deploy imajında. **P1 de uygulandı (2026-12-08 23:47):** favori toggle + `auditioned` (7C ✓) bayrakları (migration'lı), kütüphanede Çoğalt, `.mg101patch` import (`backend/patch_parse.py` + `POST /api/import-patch`, round-trip ve 6 gerçek patch ile doğrulandı), JSON indir/yükle. P1-5 (önizleme dürüstlük rozeti) **düştü**: önizleme artık tam zincir (`audioChain.js`). Backend imaj içi pytest 56 passed, canlı DB'de migration doğrulandı. Kalan: P2. · Dayanak: `frontend/src/App.jsx`, `BlockPanel.jsx`, `Knob.jsx`,
`TonePreview.jsx`, `styles.css`, `backend/app.py`/`db.py` (kod okunarak çıkarıldı).

## Mevcut durum (kısa)

Çalışan çekirdek: prompt/YouTube ile üretim, 10 bloklu editör (106–172),
NAM yaklaşık önizleme, `.mg101patch` (8402 B) indirme, kütüphane CRUD, ayarlar.
Tasarım: koyu stüdyo/amber, sol nav (Üret/Kütüphane/Ayarlar/Yardım). Eksiklerin
çoğu motor değil, **iş akışı sürtünmesi**: aksiyonlar sayfanın altında, kayıp
koruması yok, kütüphane aranamıyor, favori alanı ölü.

## P0 — küçük, frontend-ağırlıklı, hemen kazandıran

| # | Özellik | Neden / kanıt | Dokunduğu yer |
|---|---|---|---|
| P0-1 | **Yapışkan (sticky) aksiyon çubuğu**: İndir / Önizle / Kaydet / Sıfırla her zaman görünür | Aksiyonlar editörün en altında (`editor-footer`, App.jsx:607); 10 kart + mobilde sayfa sonuna kaydırma gerekiyor | `App.jsx` + `styles.css` (yalnız CSS + aynı butonların ikinci kopyası yerine footer'ı `position:sticky`) |
| P0-2 | **Kayıp koruması + geri al**: üret/sıfırla öncesi onay veya "Geri Al" toast'ı; `Reset` şu an sessiz eziyor | `handleGenerate` tonu üzerine yazıyor, `handleReset` onaysız (App.jsx:276, 338) | State'e tek undo yığını (son ton) + toast action. Backend yok |
| P0-3 | **Knob mikrofoniği**: çift tık = model varsayılanına dön, değer üzerine tıklayınca sayı girişi, `Shift` = ince ayar, görünür odak halkası | Knob yalnız görünmez `<input type=range>` kullanıyor (Knob.jsx:32); varsayılana dönme yolu yok | `Knob.jsx` (küçük) |
| P0-4 | **Kütüphane arama / sıralama / filtre**: isim + amfi modelinde ara, tarih/isim sırala, "yalnız favoriler" | Kütüphane yalnız listeliyor (App.jsx:649); kayıt büyüdükçe bulunamıyor | Frontend filtre (veri zaten istemcide). Favori toggle için P1-1 |
| P0-5 | **Sinyal zinciri şeridi**: editör üstünde aktif blokları sırayla gösteren ince şerit (P.L→GATE→…), karta tıklayınca kaydır | Zincir 5 sütunlu grid; sarıldığında sıra görünmüyor (styles `.chain`) | `App.jsx` küçük bileşen + CSS |
| P0-6 | **Model seçiminde arama**: 25 amfi / 27 kabin düz `<select>` yerine yazarak filtrelenen açılır (native `<input list>` datalist yeterli) | BlockCard.jsx:40 düz select; katalogda uzun listeler mobilde eziyet | `BlockCard.jsx`; datalist = sıfır yeni bağımlılık |

## P1 — küçük backend + UI

| # | Özellik | Neden / kanıt | Dokunduğu yer |
|---|---|---|---|
| P1-1 | **Favori gerçekten çalışsın**: yıldız toggle, favoriler üstte | `favorite` kolonu var ama insert hep 0, UI'da toggle yok (db.py:145, App.jsx:654 yalnız gösteriyor) | `db.py` update + `PUT /api/tones/{id}` gövdesine `favorite` + yıldız butonu |
| P1-2 | **Patch içe aktar (editöre yükle)**: `.mg101patch` yükle → ton editöre gelsin | Şu an yalnız Template (IR) yükleme var (Ayarlar). Parser `../NUX-MG101-Preset-Uretici/tools/nux_tone.py:inspect` içinde mevcut; app renderer yalnız render ediyor (renderer.py'de parse yok) | Yeni `POST /api/inspect` (veya import) + Üret ekranına "Patch Yükle" |
| P1-3 | **Kütüphane kartı aksiyonları**: Çoğalt, Yeniden adlandır, "7C'de denedim ✓" rozeti/audition işareti | Kartta yalnız Aç/İndir/Sil var (App.jsx:663). 7C audition hâlâ açık iş (Threads 2026-12-05) — işaretlenmezse hangi tonun cihazda denenmediği unutuluyor | `auditioned` kolonu (migration) + kart butonları; çoğalt = GET+POST istemci tarafı |
| P1-4 | **JSON dışa/içe aktar + paylaşım bağlantısı**: tonu JSON indir/yükle; mümkünse URL hash'ine ton gömme | Kütüphane sunucu DB'sine bağlı; yedek/taşıma yok (Threads: SQLite yedeği açık) | Frontend: `JSON.stringify(tone)` indir + dosya yükle (`normalizeTone` zaten var) |
| P1-5 | **Önizleme dürüstlüğü rozetleri**: preview açıkken, sesi etkilemeyen knob'ların (EQ/DLY/RVB/gain) üstünde "önizlemede yok" işareti | Preview yalnız amp+cab; knob değişimi sessizce duyulmuyor (TonePreview.jsx:60 metin var ama kart bazında değil) | `BlockCard`'a prop (previewOpen) + küçük CSS |

## P2 — sonra / reddedilenler

- **Klavye kısayolları** (`Ctrl+S` kaydet, `Ctrl+Enter` indir, blok odakları):
  P0'lar bitince tek `useEffect` ile eklenir.
- **A/B karşılaştırma** (üretilen vs kayıtlı tonu yan yana): değerli ama iki
  editör state'i demek; P1-2 (import) sonrası daha ucuz.
- **Tema/aydınlık mod, Stitch ile görsel yeniden tasarım**: çekirdek akış
  sürtünmesi varken kozmetik tur ertelenmeli. Mevcut tema tutarlı çalışıyor.
- **Doğrudan MIDI / QuickTone'a gönderme**: SPEC kuralı — yapılmaz
  (port QuickTone ile kilitli, sunucu cihaza yazamaz).
- **Önizlemede efekt zinciri (TS/EQ/DLY/RVB)**: WebAudio ile yaklaşık
  modeller mümkün ama NAM dışı her efekt ayrı iş + "yaklaşık" etiketi
  bulanıklaşır; önce P1-5 dürüstlük rozeti.
- **Mobil alt navigasyon + dokunma hedefleri**: responsive zaten 900px'te
  üst sekmeye düşüyor; telefonda asıl sorun sticky çubuk (P0-1) çözülünce
  ayrıca bakılır.

## Önerilen ilk paket (P0 tamamı)

Tek PR boyu: sticky footer, undo/onay, knob çift-tık+sayı girişi, kütüphane
arama/sıralama, zincir şeridi, datalist model arama. Backend'e dokunmaz;
risk yalnız CSS/layout. Doğrulama: `npm run build` + mevcut pytest yeşil
kalmalı (backend değişmediği için dokunulmaz bile).

Sonra P1-1 (favori) + P1-3 (audition) aynı migration turunda.

## P2 durumu (2026-12-08)

- **Klavye kısayolları: yapıldı** — `Ctrl+S` kaydet, `Ctrl+Enter` indir, `Ctrl+Z` geri al (yazı alanındayken devre dışı). Yardım'a yazıldı.
- **A/B karşılaştırma: yapıldı (tek editörlü minimal)** — "B'ye Sakla" / "A/B Değiştir" / "B'yi Temizle"; değiştirme Geri Al yığınına da girer, önizleme aktif tonu izler. İki editörlü tam karşılaştırma bilinçli olarak daha pahalı diye atlandı.
- **Stitch görsel tur: bekliyor (araç erişimi yok).** Kanıt: bu oturumda `tools.stitch` namespace yok (`Unknown tool namespace`), masaüstü opencode config'inde (`~/.config/opencode/opencode.json`) MCP anahtarları yalnız prompts.chat/context7/deepwiki/n8n/canva/rea. Stitch MCP sunucu konteynerinde kayıtlı (Threads 2026-11-12) ama bu masaüstü oturumunda çağrılamıyor; konteynerde de Google oturumu açılamıyor notu var (Ankara projesi). Çözüm yolları kullanıcıda: masaüstü config'e Stitch MCP + anahtar eklemek (sonraki oturumda araçlar gelir) ya da Stitch'siz görsel rötuş turu.

## Açık soru

P0/P1 uygulandı. Sıradaki: Stitch erişimi sağlanırsa görsel tur, yoksa P2'nin kalanı (iki editörlü A/B) ve küçük rötuşlar.
