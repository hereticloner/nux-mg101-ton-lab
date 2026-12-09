# MG-101 Tone Match — Tasarım

> **Durum:** Kullanıcı yön onayı verdi (2026-12-09): "Bizim gitarımız ve işlemcimiz tek ama sistem böyle olabilir." Bu belge onaylanırsa `writing-plans` ile uygulama planına geçilir.
> **İlham:** Tonelify Tone Matcher (https://tonelify.com/tone-match) — ses dinlemeden, belgelenmiş kayıt kurulumunu kullanıcının ekipmanına çeviren akış.

## Amaç ve neden

Uygulamada iki üretim yolu var: `/api/generate` (serbest metin prompt → LLM spec) ve `/api/analyze` (YouTube sesi indir + Gemini dinle → spec). İkisi de "şarkı söyle, ton al" işini yapıyor ama Tonelify'ın yaptığı ayrım eksik:

1. **Kullanıcının ekipmanı yapılandırılmış girdi değil.** Gitar tipi (single-coil'li S-Type mi çift humbucker mı) ve pickup pozisyonu, aynı şarkı için gain/EQ telafisini değiştirir; şu an prompt'a serbest metin olarak gömülmek zorunda.
2. **"Orijinal ton" görünür değil.** Sonuçta kayıt arkasındaki belgelenmiş kurulum (amfi, gitar, efektler) ve kaynak linkleri gösterilmiyor; kullanıcı çevirinin nedenine güvenemiyor.

Tone Match bu iki boşluğu kapatır: Tonelify düzeninde **Gitar → İşlemci → Şarkı/Parça** adımlarıyla çalışır, sonuçta **Orijinal Ton** ve **Senin Uyarlaman** iki sütun çıkar.

## Hedefler / kapsam dışı

**Hedefler**
- Yapısal ekipman profili: gitar modeli (serbest metin), gitar tipi, pickup konfigürasyonu ve pozisyonu; işlemci = **NUX MG-101** (sabit, tek seçenek — sistem ileride başka işlemciye genişleyebilir).
- Şarkı kütüphanesi: kaynak linkli, belgelenmiş orijinal kurulum + doğrulanmış MG-101 varsayılan spec'i (seed: 12 şarkı).
- Uyarlama: profil "genel/tanımsız" ise kütüphane spec'i aynen; özel gitar seçildiyse mevcut `llm.generate(base_tone=...)` hattıyla telafi kurallarına göre uyarlama. Kütüphane dışı şarkı da LLM ile eşleştirilir (kaynak linki olmadan — Tonelify da aynısını yapıyor).
- Sonuç editöre yüklenebilir; mevcut preview/render/` .mg101patch` indirme akışı aynen çalışır.

**Kapsam dışı**
- Başka işlemciye patch üretmek (MG-101 dışı seçim yalnızca ileriye dönük arayüz; backend şimdilik MG-101 kabul eder, başka değerde uyarı döner).
- Sesli analiz (`/api/analyze`) entegrasyonu — ayrı hat olarak kalır, birleştirme Faz 2.
- Önceki `2026-12-09-mg101-tone-library-spotify.md` planının Batch B (Spotify zevk tonları) işi — bu tasarım onu iptal etmez; Batch A şarkıları buradaki kütüphane tohumuna dönüşür, Batch B sonra ayrıca gelir.

## Yaklaşımlar ve seçilen

- **A) Tonelify paneli + `/api/tone-match` endpoint'i (SEÇİLDİ):** Yeni panel, yeni endpoint, `backend/song_library.json` + `backend/tone_match.py`. Mevcut `llm.generate`, `renderer.validate_tone`, `recipes.fallback_tone` aynen yeniden kullanılır.
- **B) Mevcut prompt kutusuna gitar dropdown'ı eklemek (reddedildi):** En küçük iş ama orijinal-ton/kaynak gösterimi ve iki sütun çıktısı yok; kullanıcının işaret ettiği Tonelify hissini vermez.
- **C) `/api/analyze`'a yapılandırılmış alanlar eklemek (reddedildi):** Ses yolu yavaş ve Gemini kotası yiyor; Tone Match'in değeri hızlı, metin tabanlı, kaynaklı olması.

## Mimari

### Ekipman profili (frontend → backend sözleşmesi)

```json
{
  "guitar": {"model": "serbest metin", "type": "HH|SSS|HSS|SS|other",
             "pickups": "humbucker|single|mixed", "position": "bridge|neck|middle|both"},
  "processor": "NUX MG-101"
}
```

- Frontend: paneldeki seçimler `localStorage` anahtarı `mg101.gearProfile` ile saklanır; varsayılan profil = genel (tip tanımsız) — kullanıcı kendi gitarını bir kez seçer, sonra sabitlenir.
- İşlemci seçimi arayüzde tek seçenekli select olarak durur (Tonelify düzeni korunur, ileride genişler).

### Şarkı kütüphanesi (`backend/song_library.json`)

Her kayıt:

```json
{
  "song": "Enter Sandman", "artist": "Metallica",
  "part": "rhythm", "tone_type": "distorted",
  "original": {"amp": "...", "guitar": "...", "effects": "...", "notes": "...",
               "sources": [{"title": "...", "url": "https://..."}]},
  "spec": { "...doğrulanmış MG-101 spec JSON (renderer.validate_tone'dan geçmiş)..." }
}
```

Seed listesi (12): Master of Puppets, Enter Sandman, Seek & Destroy, Floods, Slow Dancing in a Burning Room, Hotel California, Sweet Child O' Mine, Back in Black, Walk, Holy Wars, Crazy Train, Stairway to Heaven. Her kayıtta en az 1 kaynak linki zorunlu; ücretli pack içerikleri kopyalanmaz, spec'ler bağımsız knob değerleriyle yazılır (önceki planın kuralları geçerli).

### Uyarlama akışı (`POST /api/tone-match`)

Girdi: `{song, artist, part, tone_type, gear}`.

1. **Kütüphane isabeti:** `(song, artist)` normalize edilerek aranır (küçük harf, aksan/punktasyon sadeleştirme).
   - Profil genel ise → kayıt `spec` aynen döner, LLM çağrısı yok.
   - Profil özel ise → `llm.generate(prompt, base_tone=spec)`; prompt'a orijinal kurulum + gitar profili + telafi kuralları (`backend/prompt/TONE_MATCH.md`) eklenir.
2. **Kütüphane dışı:** LLM'e yapılandırılmış prompt (şarkı/sanatçı/parça/ton tipi + profil) → spec; `original.sources` boş döner.
3. **Fallback:** LLM hata verirse `recipes.fallback_tone(anahtar kelime)` (mevcut davranış) + `warning`.
4. Yanıt: `{tone, original, adaptation_notes[], source: "library"|"llm"|"recipe", song, artist}`.

**Telafi kuralları (prompt'a gider, sert matematik değil):** single-coil → gain +~10, treble +~5; humbucker → referans; boyun pickup → treble/presence +~8, gain −~5; köprü referans. LLM bu kuralları base spec'e uygular, çıktıyı `validate_tone` doğrular (mevcut retry hattı).

### Frontend paneli

`App.jsx` içine analyze paneliyle aynı desende Tone Match bölümü: popüler şarkı chip'leri (kütüphaneden ilk 5), gitar/prosesör seçimleri, şarkı/sanatçı/parça/ton tipi alanları, "Araştır ve Uyarla" butonu, altında iki sütun sonuç (Orijinal Ton: kurulum özeti + kaynak linkleri; Senin Uyarlaman: spec özeti + "Editörde Aç" butonu → mevcut `normalizeTone` üzerinden `setTone`). Kütüphaneye kaydetme mevcut `POST /api/tones` akışı.

## Kısıtlar (mevcut kurallar aynen)

- Ton adı ≤16 karakter ASCII; tüm spec'ler 8402 bayt render ile doğrulanır.
- Katalogda olmayan model/blok adı uydurulmaz; `validate_tone` kapısı mevcut.
- Repo dosyalarına kişisel Spotify profil URL/ID'si girmez (public scrub).
- Kütüphane kayıtları sunucuda `backend/recipes` tarifleriyle karışmaz; ayrı dosya, ayrı yükleyici.

## Değişecek dosyalar

- **Yeni:** `backend/song_library.json`, `backend/tone_match.py`, `backend/prompt/TONE_MATCH.md`, `backend/tests/test_tone_match.py`
- **Değişir:** `backend/app.py` (`POST /api/tone-match`), `frontend/src/App.jsx` (panel + localStorage profil)
- **Doküman:** `docs/preset-research.md` (önceki plandan; kütüphane kaynakları buraya da işlenir)

## Test

- Backend: kütüphane isabeti + genel profil LLM'siz spec döner; özel profil `base_tone` ile LLM'e gider (mock); kütüphane dışı prompt şarkı/parça içerir; LLM hatasında recipe fallback; `spec` 8402 bayt render.
- Frontend: mevcut suite yeşil + build; panel mantığı App.jsx içinde kaldığı için yeni birim test gerekmezse gerekçesi planda yazılır.

## Builder'a bırakılanlar (benim kararlarım)

- Varsayılan profil "genel" — kullanıcının gitarı bilinmediği için uydurulmuyor; UI'da bir kez seçiliyor.
- Seed 12 şarkı, 270 değil — kapsam küçük başlar, kütüphane büyütmek kayıt eklemekten ibaret.
- İşlemci tek seçenek (MG-101) ama select olarak durur.

## Ek: Tonelify çalışma mantığı analizi (2026-12-09)

Kaynaklar: tone-match sayfası, Katana/Master of Puppets örnek sayfası, MG-101 gear sayfası, /about metodu, /llms.txt.

1. **Ses işlenmiyor (matcher'da).** Akış metin tabanlı: şarkının belgelenmiş sinyal zinciri (araştırma) + kullanıcının ekipmanı → çeviri. Tek sesli parça "Tone Check": telefon mikrofonundan 8 sn, tamamen tarayıcıda, yükleme yok; knob değeri değil denge yönü verir (çamurlu/parlak/gömülü mid).
2. **İki veri katmanı:** (a) 277 tonluk kütüphane — her kayıtta raporlanan orijinal kurulum + genel 5-knob başlangıç noktası (0–10, "sanatçının ayarı" diye sunulmuyor) + sinyal zinciri + pickup + elle doğrulanmış kaynak linkleri; (b) 249 ekipman kataloğu — 113'ünde doğrulanmış kontrol listesi, olmayan "absent" işaretlenir, uydurulmaz. Kütüphane dışı şarkı LLM ile eşlenir; kaynak gösteriminde anti-hallüsinasyon politikası: elle girilip doğrulanmamış URL gösterilmez, yalnız kaynak türü adı yazılır.
3. **Çeviri mantığı (ürünün kalbi):** Tonu rig'ler arası taşıyan 4 şey — gain yapısı, EQ eğrisi, pickup pozisyonu, efekt sırası. Knob rakamları taşınmaz (tone stack'ler farklı frekanslara seslendirilmiş). Hedef panel belgelenmişse girdi olur: cihazda olmayan kontrole ayar dönülmez. Tam model yoksa eşleme **gain aralığına göre** yapılır (örn. Mark IIC+ → Katana "Lead", generic Gain 8 yerine 7; Presence yoksa Treble onun işini görür; boost palm-mute sıkılaştırmak için gain'i düşürür). Her sayfada açık limitler bölümü ("bu cihaz bunu yapamaz") + belirtiden knob'a geri bildirim döngüsü var ("çamurlu mu? → şunu çevir").
4. **MG-101 sayfası var ve bize hazır malzeme:** 5 arketip başlangıç ayarı (clean/blues/classic/metal/lead, saat yönü), tam amfi/kabin/efekt listeleri (bizim katalogla birebir), fabrika patch listesi (1C–7C, kılavuz ekran görüntüsünden). Saat→0–100 dönüşümü buradaki seed doğrulamada kullanılır.
5. **Makine-okunur dışa aktarım:** `/llms.txt` ve `/llms-full.txt` aynı veritabanından üretiliyor — kütüphane seed araştırması için ucuz kaynak adayı; yine de spec'ler kendi knob değerlerimizle yazılır.

### Bizde durum / destek haritası

- **Zaten bizde güçlü:** gerçek MG-101 kataloğu + `validate_tone` (onların 113/249 doğrulanmış-kontrol sorunu bizde yok); sesli ton çıkarma `/api/analyze` (Gemini dinleme — Tonelify'ın yapmadığı şey); patch dosyası + preview/render (onlar patch vermiyor).
- **Onlardan alınacaklar (bu tasarım):** belgelenmiş-rig kütüphanesi kaynağı ve kaynak politikası; gain-aralığı eşlemesi (`TONE_MATCH.md`); 4 taşıyıcı çeviri kuralları; iki sütunlu sonuç + açık limitler.
- **Faz 2 adayları:** belirtiden-knob'a geri bildirim ("suçum: çamurlu → bass/gain düşür") preview panelinde; kütüphane dışı şarkıda "sesle analiz et" kısayolu (mevcut analyze job'ına köprü).
