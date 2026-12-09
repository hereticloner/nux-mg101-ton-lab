# Tone Match + Spotify Özellikleri — Uygulama Planı (Native)

> Tasarım: `docs/superpowers/specs/2026-12-09-tone-match-design.md` · Araştırma: `docs/preset-research.md`
> Yürütme: Native (inline). Ruling kayıtları bu dosyada.

## Global Constraints
- Ton adı ≤16 ASCII; her spec `renderer.validate_tone` → 8402 bayt.
- Katalogda olmayan model/knob yok; amfi knob setleri modele göre değişir (JAZZ CLEAN: bright; TWEEDY: level/tone/gain) — builder knob'ları katalog parametrelerine göre filtreler.
- Ücretli pack içerikleri kopyalanmaz; Spotify profil URL/ID repo'ya girmez (kaynak notlarında yalnız sanatçı adı).
- Tohumlama idempotent: kullanıcı tonları silinmez/değiştirilmez.

## Task 1: Backend tone-match
- Create: `backend/song_library.json` (12 kayıt: orijinal rig + kaynak + amp/cab + 0–10 knob hedefleri)
- Create: `backend/tone_match.py` (`load_library`, `build_spec`, `find_entry`, `is_generic_gear`, `async match_tone`)
- Modify: `backend/app.py` (`POST /api/tone-match`, `GET /api/song-library`)
- Test: `backend/tests/test_tone_match.py` — kütüphane isabeti+genel profil LLM'siz; özel profil `base_tone` ile LLM; miss LLM; LLM hatasında recipe fallback; 12 spec'in tamamı 8402.

## Task 2: Spotify Batch B + sürümlü tohumlama
- Create: `backend/recipes/spot-*.json` ×10 (`_meta.tags:["spotify"]`, `_meta.source`)
- Modify: `backend/db.py` (`seed_version`; eski `seeded=1` = v1; v<2'de eksik tarifler `INSERT OR IGNORE`)
- Test: `backend/tests/test_db_seed.py` + tariflerin tamamı 8402 render.

## Task 3: Frontend panel + Öneriler filtresi
- Modify: `frontend/src/App.jsx` — `normalizeTone` `_meta` korur; Üret görünümüne Tone Match paneli (ekipman profili localStorage `mg101.gearProfile`, popüler chip'ler, iki sütun sonuç, "Editörde Aç"); Kütüphane görünümüne Tümü/Öneriler filtresi + kartta kaynak satırı.
- Doğrulama: frontend testleri + build.

## Task 4: Canlıya alma
- DB yedeği → `deploy/deploy.sh` → health + `/api/tones` sayımı (5+12+10, çift yok) + `/api/tone-match` kütüphane isabeti canlı doğrulama.

## Rulings
- Ruling: `prompt/TONE_MATCH.md` ayrı dosya yerine telafi kuralları `tone_match.py` içinde prompt metni — daha az dosya, aynı işlev — maliyeti: uzun prompt dosyada değil kodda.
- Ruling: Kütüphane spec'leri statik JSON yerine deterministik builder (amp+hedefler→spec) — 12 el yazısı spec yerine tek builder, knobs katalog filtresiyle — maliyeti: karakter nüansları builder iskeletiyle sınırlı.

## Ledger (Native tamamlandı — 2026-12-09)
- Task 1: complete — `tests/test_tone_match.py` 5/5 (kütüphane 12, generic LLM'siz, özel profil base_tone, miss fallback, 12 spec 8402).
- Task 2: complete — `tests/test_db_seed.py` 2/2 (15 tarif 8402, seed_version v1→v2 idempotent).
- Task 3: complete — frontend 74/74 test + build; panel + Öneriler filtresi; canlıda yakalanan kusur düzeltildi (`/api/tones` artık `_meta` döner, `test_api.py` 2 yeni test).
- Task 4: complete — sunucu DB yedeği (`tones.db.bak-20261209`) → deploy health=200 → canlı: 19 ton (10 Spotify), tekil ID, tone-match MoP → `library` UBER HIGAIN + orijinal kurulum.
- Final: self-review (ayrı reviewer koşulmadı) — tek Important bulgu canlı doğrulamada bulundu ve düzeltildi (liste `_meta`); kalan Minor yok.
- Task 5 (dal düzeltme, 2026-12-09 10:06): complete — origin/master ile merge (`d7cb6b0`), 5 çakışma iki taraflı korundu; ship `shipped` (cf92834); GitHub `3cd58ee`; sunucu merged kodla deploy + canlı doğrulama (auditioned/import-patch/tone-match).
- Ruling: Sunucu kopyası vault'un gerisindeydi (preview-v2 dosyaları yoktu); ilk deploy restart-loop'a girdi → tüm `backend/` + `frontend/src` senkronlanıp yeniden deploy edildi. Preview-v2 de böylece canlıya çıktı (kulak testi hâlâ kullanıcıda) — maliyeti: test edilmemiş kulak kapısı canlıda.
