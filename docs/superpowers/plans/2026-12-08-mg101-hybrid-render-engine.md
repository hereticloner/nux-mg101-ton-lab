# MG-101 Hybrid Render Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sunucu tarafında Pedalboard + NAM çıkarımıyla spec'ten WAV render eden ikinci motoru hibrit düzene eklemek; tarayıcı önizlemesi canlı deneme olarak kalır.

**Architecture:** `backend/render_engine.py` zinciri kurar (gate→cmp→efx→NAM→cab→EQ→mod→delay→reverb→limiter), mevcut jobs altyapısıyla asenkron render eder, çıktıyı cache'ler. Amfi çıkarım yolu Faz 0 spike'ıyla seçilir (native core / VST3 / torch sırası).

**Tech Stack:** Python 3.12, Pedalboard (pin'li sürüm), NAM çıkarımı (spike kararı), FastAPI mevcut jobs, React mevcut panel.

**Spec:** `docs/superpowers/specs/2026-12-08-hybrid-render-engine-design.md`

## Global Constraints

- Tone3000 `.nam` dosyaları repo'ya girmez; `/data/nam-models/` altında sunucuda durur, fetch scripti repodadır.
- Render tek eşzamanlı koşar; cache anahtarı spec+DI hash'idir.
- Bellek limiti spike sonucuyla kesinleşir; mevcut 512 MB aşılmadan önce karar belgelenir.
- Vault commitleri ship üzerinden; public sync scrub'ı fail-closed.

## Review Focus

1. Zincir parametre eşlemesi tarayıcı chainMap'inden sapmasın: aynı tablolar, aynı varsayılanlar (Task 3 testleri iki tarafı da pinler).
2. Çıktı seviyesi: render WAV'ı kırpmasın; limiter + RMS ölçümü raporda (Task 3, 6).
3. Capture eşlemesi olmayan amfiler demo capture'a düşer, sessizce yanlış model çalmaz (Task 4).
4. Render job'u takılırsa zaman aşımı ve tekil kilit bırakma (Task 5).
5. Lisans: hiçbir `.nam` dosyası commit'e girmez (Task 4 + gitignore).

---

### Task 1: Faz 0 spike — amfi çıkarım yolu + Pedalboard render

**Files:**
- Create: `docs/superpowers/spike-2026-12-08-render-engine.md`

**Interfaces:**
- Consumes: mevcut demo capture (`frontend/public/preview/models/jcm.nam`, A2), DI kayıtları.
- Produces: kapı kararı: çıkarım yolu (native core derleme / Tone3000 Linux VST3 / torch), 10 sn render süresi ve bellek rakamları.

- [ ] **Step 1: Pedalboard kurulum denemesi**

Geçici ortamda `pip install pedalboard` (sürümü pinle) + boş zincir render zamanlaması.

- [ ] **Step 2: NAM çıkarım adaylarını sırayla dene**

1) Tone3000 eklentisi Linux VST3 indirmesi var mı kontrol et; varsa Pedalboard `load_plugin` ile yükle.
2) Yoksa NAMcore native derleme (CMake, core alt modülü) — kütüphane/CLI çıktısı al.
3) İkisi de olmazsa torch `neural-amp-modeler` paketi ile çıkarım süre/bellek ölç.

- [ ] **Step 3: Uçtan uca 10 sn render + rapor**

DI → çıkarım → Pedalboard zinciri (tek Distortion + Convolution) → wav; süre, bellek (container stats), ses varlığı (RMS) rapora yazılır. Kapı: çıkarım yolu seçildi ve rakamlar kabul edilebilir.

### Task 2: Capture eşlemesi + fetch scripti

**Files:**
- Create: `backend/nam_models.py` (eşleme tablosu)
- Create: `deploy/fetch-nam-models.sh`
- Modify: `.gitignore` (`/data/` zaten? kontrol et, `*.nam` ekle)
- Test: `backend/tests/test_nam_models.py`

**Interfaces:**
- Produces: `CAPTURE_MAP: dict[str, str]` (MG-101 amp adı → sunucu dosya adı), `resolve_capture(amp_name) -> Path` (yoksa demo capture'a düşer), fetch scripti Tone3000'den eşlenmiş A2 dosyalarını `/data/nam-models/` altına çeker (en az: BRIT 800, DUAL RECT, DELUXE RVB, JAZZ CLEAN, SLO 100, DIE VH4 karşılıkları).

- [ ] **Step 1: Kırık testler (eşleme + fallback)**

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula + script**

- [ ] **Step 4: Yeşil gör, ship**

### Task 3: Render zinciri — `backend/render_engine.py`

**Files:**
- Create: `backend/render_engine.py`
- Test: `backend/tests/test_render_engine.py`

**Interfaces:**
- Produces:
  - `build_chain(spec: dict, catalog: dict, nam_model_path: Path, cab_ir_path: Path)` — Pedalboard zinciri (chainMap.js portu: EFX profilleri, MOD tipleri, RVB tipleri aynı tablolar).
  - `render_wav(spec, di_path, out_path, nam_model_path, cab_ir_path) -> dict` — `{"duration_sec", "rms_db", "peak_db"}` özeti.

- [ ] **Step 1: Kırık testler**

Zincir kurulumu (firesiz, pedalboard mock'lu veya gerçek — spike ortamına göre), parametre eşlemesi pinleri (örn. TS drive 20 → Distortion gain karşılığı), çıktı ölçümü (2 sn sine DI → RMS ölçümü var ve kırpma yok).

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula**

Gate: numpy zarf kapısı (kısa). EQ: shelf/ladder filtreler (Pedalboard'da peaking yoksa LowShelf+HighShelf+ladder bileşimi — spike/uygulama notu).

- [ ] **Step 4: Yeşil gör, ship**

### Task 4: Render job'u + uçlar

**Files:**
- Modify: `backend/app.py`, `backend/jobs.py` (gerekirse)
- Test: `backend/tests/test_render_api.py`

**Interfaces:**
- Produces:
  - `POST /api/render-audio` `{tone, di_key|section}` → render job'u (202, job_id).
  - `GET /api/renders/{id}/audio` → wav dosyası.
  - Cache: spec+DI hash → hazır wav varsa job anında `done` döner; tekil kilit (dosya kilidi/zaman aşımı 600 sn).

- [ ] **Step 1: Kırık testler** (job yaşam döngüsü, cache isabeti, eşzamanlılık kilidi stub'larla)

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula**

- [ ] **Step 4: Yeşil gör, ship**

### Task 5: Önizleme paneline render düğmesi (frontend)

**Files:**
- Modify: `frontend/src/TonePreview.jsx`, `frontend/src/styles.css`
- Test: mevcut frontend testleri + build

**Interfaces:**
- Produces: "Sunucuda render et ve dinle" düğmesi → job polling (mevcut panel desenleriyle) → sonuç `<audio>` çalma + WAV indir bağlantısı + RMS/peak bilgisi.

- [ ] **Step 1: Uygula** (mevcut busy/feedback desenleri aynen)

- [ ] **Step 2: Test + build yeşil, ship**

### Task 6: Canlıya alma + kulak kapısı

**Files:**
- Sunucu: fetch scriptiyle capture'lar, imaj kurulumu (spike'a göre bağımlılıklar), mem_limit kararı.

- [ ] **Step 1: Sunucuya kur, health doğrula**

- [ ] **Step 2: Duman:** aynı spec tarayıcı önizlemesi vs sunucu render — kullanıcı kulakla karşılaştırır.

- [ ] **Step 3: Ship + GitHub sync** (`.nam` dosyalarının git'e girmediğini doğrula)

---

## Kapsam dışı (sonraki planlar)

- Bölümden render (dalga formu seçimiyle birleşim), B1 spektrum karşılaştırma döngüsü, B2 cihaz kalibrasyonu.
