# MG-101 Tone Library Expansion + Spotify Suggestions Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Kütüphaneye yeni tonlar eklemek (internet araştırmasından çevrilmiş gerçek ayarlar + kullanıcının Spotify playlist zevkine göre özgün tonlar) ve bunları "Öneriler" olarak işaretleyip listeleyebilmek.

**Architecture:** Yeni tonlar mevcut tarif sistemi (`backend/recipes/*.json`) ile gelir; tohumlama sürüm mekanizmasıyla canlı veritabanına idempotent eklenir. Spec'lere isteğe bağlı `_meta` alanı (etiket/kaynak) eklenir; renderer bilinmeyen üst alanları yok sayar (doğrulandı), frontend `normalizeTone` meta'yı koruyacak şekilde genişletilir. Araştırma dokümanı repo'da linklerle durur; kişisel playlist URL/ID'si repo dosyalarına asla girmez.

**Tech Stack:** Mevcut tarif JSON formatı, FastAPI/SQLite, React. Bağlam kaynakları: Tonelify, ToneAdapt, ChopTones katalog sayfaları (yalnız referans), fabrika patch listesi (kılavuz), Spotify herkese açık playlist'leri.

**Spec:** Bu plan; önceki tasarım: `docs/superpowers/specs/2026-12-08-mg101-song-tone-extraction-design.md`

## Araştırma Bulguları (planın dayanağı)

### İnternet kaynakları

| Kaynak | Ne veriyor | Link |
|---|---|---|
| Tonelify MG-101 sayfası | 5 başlangıç ayarı (saat yönü), tam fabrika patch listesi, zincir kurma kuralları | https://tonelify.com/gear/nux-mg-101 |
| ToneAdapt MG-101 | 24 şarkı için amfi + knob değerleri (0–10 ölçeği), şarkı sayfalarında tam zincir | https://www.toneadapt.com/amps/nux-mg-101 |
| ChopTones MG-101 pack'leri | Ücretli (€19,90): Essentials, GOAT vol3, Grunge vol1 (şarkı listeleri referans) | https://www.choptones.com/products/essentials-nux-mg-101 |
| Jimmy Lin "JL-British Pack" | Ücretsiz patch videosu/demosu | https://www.youtube.com/watch?v=Gp5yME3YOeY |
| YouTube MG-101 Patches playlist | Ücretsiz patch yayınları | https://www.youtube.com/playlist?list=PLrxXQYEp-_ug--NQc2vadrx0qByXNGtDm |
| BestGuitarPatches | Ücretsiz indirme iddiası (içerik kalitesi zayıf; dikkatli kullan) | https://bestguitarpatches.com/download-free-nux-mg-101-guitar-patches/ |

Dönüşüm notu (Tonelify saat yönü → 0–100): düğme yayını 7:00→5:00 kabulüyle 12:00=50, 1:00≈58, 2:00≈67, 9:00=25, 11:00≈42. ToneAdapt 0–10 değerleri ×10.

### Spotify zevk profili (herkese açık 7 playlist)

| Playlist | Baskın sanatçılar | Ton karşılığı |
|---|---|---|
| Melodic Death Metal (like) | Be'lakor, Insomnium, Omnium Gatherum, Kalmah, In Flames, Children Of Bodom, Wintersun | Sıkı melodik ritim + melodik lead |
| post-rock gitar | Sleep Dealer, April Rain, Silent Island, Message To Bears, Les Discrets, Can Bora Tanzer | Ambient clean, delay/reverb ağırlıklı |
| rock ağırmış | W.A.S.P., Judas Priest, Dio, Accept, Helloween, Metal Church, Yngwie | 80'ler heavy crunch/lead |
| Türkçe bişeyler | mor ve ötesi, Şebnem Ferah, Yavuz Çetin, Madrigal, Son Feci Bisiklet, Jakuzi, Hayko Cepkin | Türkçe rock: clean/crunch/lead üçlüsü |
| Weltschmerz | Anathema, Radiohead, Midlake, Low, King Crimson, Camel | Atmosferik/prog clean |
| alka-line, Kalanlar | (bu turda açılmadı; isteğe bağlı derinleştirme) | — |

Not: Gerçek dinleme geçmişi (son çalınanlar/Top Tracks) herkese açık değil; bu plan herkese açık playlist'leri vekil alır. Gerçek geçmiş istenirse sunucudaki Downtify aynasından çekme ayrı bir faz olur (Faz 2 adayı).

## Global Constraints

- Ton adı: en fazla 16 karakter, ASCII (renderer `ascii_name` + frontend `slice(0,16)` doğrulandı). Şarkı adları kısaltılır ("SWEET CHILD", "TEEN SPIRIT").
- Model/parametre adları katalogdaki birebir adlarla (`validate_tone` 8402 bayt render ile her ton doğrulanır).
- Ücretli pack içerikleri (ChopTones dosyaları/ayar dökümleri) kopyalanmaz; yalnız şarkı ilhamı/isim referansı kullanılır. Her ton kendi knob değerleriyle bağımsız yazılır.
- Kullanıcının Spotify profil URL'si ve kullanıcı ID'si hiçbir repo dosyasına girmez (public sync). Kaynak notlarında yalnız sanatçı adı/playlist adı geçer.
- Tohumlama idempotent: aynı tarif iki kez eklenmez, kullanıcı tonları silinmez/değiştirilmez.

## Review Focus

1. Saat yönü dönüşümü hatası tonu tamamen yanlış yapar: her çeviride hem saat hem 0–100 karşılığı dokümana yazılır (Task 3).
2. ToneAdapt sayfalarındaki abartılı zincir anlatıları katalogda olmayan blok/ayar uydurabilir: her değer katalogla çaprazlanır (Task 3).
3. Tohumlama canlı DB'de çift ekleme yaparsa kütüphane kirlenir: idempotent test + canlıda sayım doğrulaması (Task 2, 6).
4. `_meta` alanı renderer/patch formatını bozmamalı: meta yalnız spec JSON'unda yaşar, 8402 bayt çıktısı değişmez (Task 5 testi).
5. Gizlilik: public repoda Spotify URL/ID taraması ship öncesi ayrıca yapılır (Task 6).

---

### Task 1: Araştırma dokümanı (linkler + dönüşüm tablosu)

**Files:**
- Create: `docs/preset-research.md` (public-güvenli: kaynaklar, linkler, saat→0–100 dönüşümü, şarkı→amfi tablosu; profil URL'si YOK)

**Interfaces:**
- Produces: Task 3–4'ün çevireceği kaynak tablosu.

- [ ] **Step 1: Kaynak tablosunu yaz**

Yukarıdaki bulgular + ToneAdapt ilk 10 şarkı (amfi, drive/bass/treble) + Tonelify 5 başlangıç ayarı (saat ve 0–100 karşılığı).

- [ ] **Step 2: Ship (vault)**

### Task 2: Sürümlü tohumlama (`db.py`)

**Files:**
- Modify: `backend/db.py` (seeded bayrağı → `seed_version`; eski `seeded=1` v1 sayılır)
- Test: `backend/tests/test_db_seed.py`

**Interfaces:**
- Produces: açılışta `seed_version < 2` ise eksik tarifler `INSERT OR IGNORE` ile eklenir (id = dosya kökü, mevcut davranış korunur), sonra `seed_version=2`.

- [ ] **Step 1: Kırık testi yaz**

```python
def test_seed_v2_adds_new_recipes_without_duplicates(tmp_path, monkeypatch):
    # v1 DB: seeded=1 + 5 eski tarif; yeni tarif dosyasi eklenince init_db onu da ekler, eskileri cogaltmaz
```

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula**

- [ ] **Step 4: Yeşil gör, ship**

### Task 3: Kaynaklı preset çevirileri (Batch A, ~8 ton)

**Files:**
- Create: `backend/recipes/song-<slug>.json` (her biri: name ≤16 ASCII, bpm, blocks)

**Interfaces:**
- Consumes: Task 1 tablosu + `prompt/TONES.md` zincir kuralları (gate seviyesi, TS kullanımı, kabin eşlemesi).
- Produces: ENTER SANDMAN (Slo), HOTEL CALIFORNIA (Deluxe RVB), SWEET CHILD (Uber), BACK IN BLACK (Uber), WALK (Slo/Fireman), HOLY WARS (Slo), CRAZY TRAIN (Uber), STAIRWAY (Deluxe RVB) — her biri tam spec (amp knob'ları kaynak değerden, geri kalan zincir TONES.md kurallarıyla).

- [ ] **Step 1: Test listesini yaz**

```python
def test_batch_a_recipes_validate_and_render_8402():
    for stem in [...]:
        tone = load(stem)
        assert len(renderer.validate_tone(tone)) == 8402
```

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Tarifleri yaz**

- [ ] **Step 4: Yeşil gör, ship**

### Task 4: Spotify zevkine göre özgün tonlar (Batch B, ~10 ton)

**Files:**
- Create: `backend/recipes/spot-<slug>.json` (her birinde `_meta: {tags: ["spotify", ...], source: "<sanatçı/vibe>"}`)

**Interfaces:**
- Produces:
  - `MELODIC DM` ritim (DUAL RECT/DIE VH4 sıkı, RECT 412) + `MELODIC LEAD` (FIREMAN HBE, tape delay, plate)
  - `POSTROCK AMB` (JAZZ CLEAN + comp + chorus + DIGI DELAY + SHIMMER) + `POSTROCK SWELL` (DELUXE RVB + spring + delay)
  - `80S HEAVY` (BRIT 800 + TS, V30 412)
  - `TR CLEAN` (DELUXE RVB + spring), `TR CRUNCH` (BRIT BLUES + TS düşük), `TR LEAD` (SLO 100 + plate)
  - `ATMOSPHERIC` (JC + chorus + hall, Anathema/Radiohead vibe)
  - `GRUNGE ALT` (CALI CRUNCH/BRIT 800, ChopTones grunge listesi ilhamıyla)

- [ ] **Step 1: Batch A'daki doğrulama testine bu stem'leri ekle**

- [ ] **Step 2: Tarifleri yaz (validate 8402)**

- [ ] **Step 3: Yeşil gör, ship**

### Task 5: Öneriler yüzeyi (`_meta` koruma + filtre)

**Files:**
- Modify: `frontend/src/App.jsx` (normalizeTone meta korur; kütüphane görünümüne "Öneriler" filtresi + kartta kaynak satırı)
- Test: `frontend/src/sectionUtils.test.js` varsa meta yardımcı testi veya mevcut suite'e ek

**Interfaces:**
- Produces: `_meta.tags` içinde `spotify` olan tonlar "Öneriler" filtresinde görünür; kartta `source` metni gösterilir. Renderer çıktısı değişmez (meta spec'te yaşar, patch'e girmez).

- [ ] **Step 1: Kırık testi yaz** (meta'lı ton normalize sonrası meta'yı korur)

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula**

- [ ] **Step 4: Yeşil gör + build, ship**

### Task 6: Canlıya alma ve doğrulama

**Files:**
- Sunucu: `/DATA/AppData/nux-tone/tones.db` yedeği → imaj kurulumu → seed v2 koşumu

- [ ] **Step 1: DB yedeği al, imajı kur**

- [ ] **Step 2: Doğrula**

Kütüphane sayımı (eski 5 + yeni ~18, çift yok), her yeni ton için `/api/render` 8402 bayt, önizleme panelinde bir Spotify tonu render'ı.

- [ ] **Step 3: Gizlilik taraması**

Public kopyada profil URL/ID ve kullanıcı adı kalıntısı yok (`deploy/sync-vault-to-github.sh` scrub + elle grep).

- [ ] **Step 4: Ship + GitHub sync**

---

## Kapsam dışı / Faz 2 adayları

- Gerçek dinleme geçmişi (Downtify aynasından son çalınanlar/Top Tracks ile dinamik öneri üretimi).
- Şarkı linkinden otomatik öneri (mevcut analyze hattına "bu şarkıya yakın kütüphane tonları" eşlemesi).
- Ücretli pack'lerin satın alınıp sunucuya çekilmesi (kullanıcı kararı; dosyalar repo'ya girmez).
