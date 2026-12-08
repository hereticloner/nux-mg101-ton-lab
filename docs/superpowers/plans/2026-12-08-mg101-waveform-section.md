# MG-101 Waveform Section Selection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Kullanıcının şarkı dalga formunda seçtiği aralığı ve lead/ritim rolünü dinleme hattına bağlamak; istekleri kota-duyarlı ve yavaşlatmak.

**Architecture:** İndirilen tam ses her işte saklanır; sunucu peaks üretir, tarayıcı dalga formunu çizip aralık seçtirir; bölüm işi tek aralığı (≤45 sn) tek dinleme çağrısıyla analiz eder. Kota koruması üç katmanlıdır: çağrı aralığı, günlük sayaç, hash cache.

**Tech Stack:** Python 3.12 (FastAPI), ffmpeg/yt-dlp (mevcut imaj), Google Gemini `gemini-3.5-flash`, React 18 canvas dalga formu. Önceki planın üzerine eklenir (jobs/audio_prep/google_listen/app/llm genişler).

**Spec:** `docs/superpowers/specs/2026-12-08-waveform-section-design.md`

## Global Constraints

- Anahtar yalnız sunucu `.env`'de; planlar, kod ve vault anahtar değeri içermez.
- Bölüm süresi sunucuda da 5–45 sn arasına clamp'lenir; tek bölüm = en fazla 1 dinleme çağrısı.
- Kota koruması env ile ayarlanır: `GOOGLE_LISTEN_MIN_INTERVAL_SEC` (varsayılan 15), `GOOGLE_LISTEN_DAILY_CAP` (varsayılan 60).
- Vault commit adımı `sh scripts/sandbox-ship.sh` / `vault_git_sync.py --mode ship`; ham git yok.
- Decode yalnız ffmpeg; el yazısı örnek parse yok (24-bit dersi).

## Review Focus

1. Kota aşımı sessizce fallback'e düşürmesin: tavan durumunda kullanıcıya açık uyarı (Task 2).
2. Aralık clamp'i atlanamaz: UI bozuk da olsa sunucu 45 sn üstünü reddeder/kısar (Task 3).
3. Cache zehirlenmesi: farklı rol aynı klibi cache'den dönemez — anahtara rol dahil (Task 2).
4. Büyük dosyada peaks üretimi belleği şişirmesin: decode 600 sn tavanlı (mevcut) (Task 4).
5. Eski otomatik akış bozulmasın: rol/aralık yoksa mevcut davranış aynen (Task 5 testleri).

---

### Task 1: Kota koruması — aralık + günlük sayaç + cache (`google_listen.py`)

**Files:**
- Modify: `backend/google_listen.py`
- Test: `backend/tests/test_google_listen.py`

**Interfaces:**
- Produces: `analyze()` öncesi `_guard()` — aralık beklemesi ve günlük sayaç (`db.get_setting/set_setting`: `listen_date`, `listen_count`); cache: `/data/listen-cache/<sha256>.json` (anahtar: model + rol + wav sha256). Cache isabeti API çağrısı yapmaz, sonuca `cached: true` ekler.

- [ ] **Step 1: Kırık testler**

```python
def test_daily_cap_blocks_further_calls(tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_LISTEN_DAILY_CAP", "1")
    # ilk cagri sayaci doldurur, ikinci net hatayla durur
    ...

def test_cache_hit_skips_api(tmp_path, monkeypatch):
    # ayni wav+rol ikinci kez: httpx.post hic cagrilmaz
    ...

def test_min_interval_waits(monkeypatch):
    # son cagri zamani simdi ise bekleme en az interval kadar olur (sleep enjekte edilerek olculur)
    ...
```

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula**

`_last_call_ts` db setting'de; çağrı öncesi `wait = interval - (now-last)` pozitifse `_sleep(wait)`. Sayaç: tarih bugün değilse sıfırla; cap aşıldıysa `GoogleListenError("gunluk dinleme kotasi doldu")`. Cache dosyası varsa onu dön (usage'e dokunma).

- [ ] **Step 4: Yeşil gör, ship**

### Task 2: İndirme cache'i + bölüm hazırlığı + peaks (`audio_prep.py`)

**Files:**
- Modify: `backend/audio_prep.py`
- Test: `backend/tests/test_audio_prep.py`

**Interfaces:**
- Produces:
  - `prepare_section(source_path, start_sec, duration_sec, workdir) -> PreparedAudio` (tek segment, clamp 5–45 sn).
  - `write_peaks(source_or_wav_path, out_path) -> dict` — `{"duration_sec": float, "peaks": [0..1 float...]}` (0,1 sn başına max zarf).
  - URL indirimi `db.data_dir()/downloads/<sha256(url)>/` altında cache'lenir; `prepare()` önce cache'e bakar.

- [ ] **Step 1: Kırık testler**

```python
def test_prepare_section_uses_offset_and_clamps(tmp_path):
    # 10 sn dosya, baslangic 8, sure 45 -> segment ~2 sn (dosya sonuna kisitli)
    ...

def test_peaks_cover_duration(tmp_path):
    # 3 sn ses -> ~30 tepe, her biri 0..1 araliginda
    ...

def test_download_cache_reused(tmp_path, monkeypatch):
    # ayni URL ikinci prepare'da _download cagrilmaz
    ...
```

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula**

Bölüm decode: `ffmpeg -ss <start> -i <src> -t <dur> -vn -ar 16000 -ac 1 -f s16le -` (giriş seek). Peaks: tam decode'lu dizinin 0,1 sn pencerelerinde max. Cache: indirilen dosya `source.wav` olarak cache dizinine taşınır, `meta.json` başlığı tutar.

- [ ] **Step 4: Yeşil gör, ship**

### Task 3: Uçlar — peaks/audio + bölüm job'u (`app.py`, `jobs.py` runner)

**Files:**
- Modify: `backend/app.py`
- Test: `backend/tests/test_jobs_api.py` (genişletme)

**Interfaces:**
- Produces:
  - `GET /api/jobs/{id}/peaks` → peaks JSON (hazır değilse 404 `peaks hazir degil`).
  - `GET /api/jobs/{id}/audio` → işin ses dosyası (FileResponse).
  - `POST /api/analyze` ek alanlar: `source_job_id`, `start_sec`, `duration_sec`, `role` (`lead|rhythm`); bölüm modunda runner `prepare_section` + rol bağlamlı dinleme koşar, sonuçta `role` ve `section` alanları döner.

- [ ] **Step 1: Kırık testler**

```python
def test_peaks_and_audio_endpoints(client):
    # dosya yuklemeli is -> peaks 200 + audio 200 wav/opus bayti

def test_section_job_uses_role_and_range(client, monkeypatch):
    # analyze stub'i rol ve segment suresini gordugunu kaydeder
    ...
```

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula**

Runner: bölüm modu ayrı aşama adı `section` ile `prepare_section` çağırır; kaynak dosya `source_job_id` iş dizininden bulunur. Rol, Task 5 promptuna bağlanır (bu görevde bağlam dict'e yazılır).

- [ ] **Step 4: Yeşil gör, ship**

### Task 4: Dalga formu seçici UI (`frontend/src/App.jsx` + `sectionUtils.js`)

**Files:**
- Create: `frontend/src/sectionUtils.js`
- Create: `frontend/src/sectionUtils.test.js`
- Modify: `frontend/src/App.jsx`
- Modify: `frontend/src/styles.css` (gerekirse asgari)

**Interfaces:**
- Produces: `clampSelection(start, end, duration)` (5–45 sn, sınırlar içinde), `formatTime(sec)` saf yardımcıları + testleri.
- UI: canvas üzerinde peaks çubukları; sürükle-seç; seçim etiketi (süre aralığı); `<audio>` ile seçimi dinle; Lead/Ritim seçimi; "Bu aralıktan ton çıkar" butonu bölüm job'u başlatır ve sonucu mevcut özet kartına yazar.

- [ ] **Step 1: Kırık testler (saf yardımcılar)**

```js
test("clampSelection 45 saniyeyi asamaz ve 5 saniyenin altina inemez", () => { ... })
test("formatTime mm:ss verir", () => { ... })
```

- [ ] **Step 2: Koş, kırmızı gör** (`npm test`)

- [ ] **Step 3: Uygula**

Canvas: peaks dizisinden çubuklar; pointer olaylarıyla seçim; seçim dikdörtgeni yarı saydam kaplama. Oynatma: gizli `<audio src=/api/jobs/{id}/audio>`; seçim dinleme başlangıcı seek + sonda pause. Rol: iki seçenekli düğme grubu (varsayılan ritim).

- [ ] **Step 4: Build + testler yeşil, ship**

### Task 5: Rol promptu (`google_listen.py` + `llm.py`)

**Files:**
- Modify: `backend/google_listen.py`
- Modify: `backend/llm.py`
- Test: `backend/tests/test_google_listen.py`, `backend/tests/test_analyze_generate.py`

**Interfaces:**
- Produces: `analyze(wav, context)` içinde `context["role"]` varsa prompta rol odağı cümlesi eklenir; `analyze_and_generate` analizdeki rolü spec talimatına işler (lead: delay/gain vurgusu mevcut TONES.md kurallarıyla).

- [ ] **Step 1: Kırık testler**

```python
def test_role_focus_in_prompt(monkeypatch):
    # role="lead" -> istek metninde LEAD odak cumlesi var

def test_role_reaches_spec_prompt(monkeypatch):
    # stage2 promptu rol bilgisini tasir
    ...
```

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula**

- [ ] **Step 4: Yeşil gör, ship**

### Task 6: Canlıya alma + kulak kapısı

**Files:**
- Sunucu güncelleme (scp + imaj kurulumu, mevcut yol), gerekirse compose dokunulmaz.

**Interfaces:**
- Consumes: Task 1–5.

- [ ] **Step 1: İmajı kur ve ayağa kaldır, health doğrula**

- [ ] **Step 2: Uçtan uca duman:** bölüm job'u (kaynak işten aralık seçimi) → analiz + ton; cache ikinci denemede API'siz.

- [ ] **Step 3: Kulak kapısı (kullanıcıda):** kendi şarkısında lead ve ritim aralıklarıyla iki deneme; rol farkı duyuluyor mu?

- [ ] **Step 4: Ship + GitHub sync**

---

## Kapsam dışı (sonraki planlar)

- B1 preview/şarkı karşılaştırma döngüsü, B2 cihaz kalibrasyonu (önceki planlardaki gibi ayrı işler).
