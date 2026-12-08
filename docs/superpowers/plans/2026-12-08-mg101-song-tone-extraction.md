# MG-101 Song Tone Extraction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** YouTube linkinden (veya yüklenen ses dosyasından) şarkının gitar tonunu ölçerek + Gemini ile dinleyerek çıkarıp mevcut katalog kısıtlı spec üretim hattına bağlamak.

**Architecture:** Sunucu tarafında yt-dlp ile ses edinilir, ffmpeg ile segmentler 16 kHz mono wav'a çevrilir (RMS normalize), numpy DSP özellikleri çıkarılır; Google Gemini API (`gemini-3.5-flash`, doğrudan) sesi dinleyip yapılandırılmış analiz JSON'u üretir; ikinci tur mevcut LLM hattıyla spec'e çevirir. Uzun işler asenkron job olarak koşar. B halkası (preview/cihaz kalibrasyonu) bu planın dışında, ayrı planlarla gelir.

**Tech Stack:** Python 3.12 (FastAPI), ffmpeg + yt-dlp (imaj), numpy, Google Gemini REST (`generateContent`, `inline_data`), React 18 (mevcut), pytest + node --test (mevcut).

**Spec:** `docs/superpowers/specs/2026-12-08-mg101-song-tone-extraction-design.md`

## Global Constraints

- Preview "yaklaşık" etiketi aynen kalır; sunucu render'ı, canlı giriş, cihaza yazma yoktur (SPEC hard rule'ları).
- Bellek limiti 512 MB (compose `mem_limit: 512m`) aynen korunur; ağır işler subprocess job olarak koşar, toplam ses ≤ 60 sn ile sınırlıdır.
- Gizli anahtarlar yalnız sunucu `.env`'de yaşar (`GOOGLE_API_KEY`); sohbete, vault'a ve public repoya girmez. Public sync scrub'ı fail-closed'dır.
- Vault'ta commit adımı `sh scripts/sandbox-ship.sh` ile yapılır; ham `git add/commit` yok.
- Ses çözümleme el yazısıyla örnek parse edilmez; her decode ffmpeg üzerinden s16le 16 kHz mono yapılır (24-bit hatası dersi).
- Dinleme modeli varsayılanı `gemini-3.5-flash`; 503 kapasite hatasında tek retry, sonra başlık+tarif fallback'i ve açık uyarı — sessiz stereotip yasak.

## Review Focus

1. 24-bit/float WAV yanlış okuma → gürültü dinlemesi: decode yalnız ffmpeg; 24-bit fixture testi bunu pinler (Task 3).
2. Google 503 / 300 sn header timeout (ölçüldü): job sonsuza takılmaz, timeout + tek retry + fallback uyarısı (Task 5).
3. yt-dlp bot-block / video kaldırma: kullanıcıya net hata + dosya yükleme yolu açık kalır (Task 3–4).
4. Maliyet şişmesi: segment toplamı ≤ 60 sn; usageMetadata job kaydında gösterilir (Task 3, 5).
5. `GOOGLE_API_KEY` yoksa: analyze ön-uçtan net hata verir, mevcut generate hattı etkilenmez (Task 6).

## File Structure

- Modify: `Dockerfile` — ffmpeg (apt) + yt-dlp (pip) eklenir.
- Modify: `backend/requirements.txt` — `yt-dlp`, `numpy` eklenir.
- Create: `backend/audio_prep.py` — segment çıkarma, 16 kHz mono normalize, DSP özellikleri (tek sorumluluk: ses hazırlığı).
- Create: `backend/google_listen.py` — Gemini doğrudan dinleme istemcisi + analiz şeması.
- Create: `backend/jobs.py` — `/data/jobs` üzerinde job yaşam döngüsü.
- Modify: `backend/app.py` — `POST /api/analyze`, `GET /api/jobs/{id}` uçları.
- Modify: `backend/llm.py` — iki turlu üretim (`analyze_and_generate`) + fallback.
- Modify: `frontend/src/App.jsx` — analiz paneli (link/dosya, job durumu, özet, spec uygulama).
- Create: `docs/superpowers/spike-2026-12-08-song-listen.md` — Faz 0 spike raporu.

---

### Task 1: İmaj bağımlılıkları (ffmpeg + yt-dlp)

**Files:**
- Modify: `Dockerfile`
- Modify: `backend/requirements.txt`

**Interfaces:**
- Consumes: mevcut Dockerfile (python:3.12-slim tabanlı).
- Produces: `ffmpeg` ve `yt-dlp` komutları konteynerde kullanılabilir; sonraki tüm görevler buna dayanır.

- [ ] **Step 1: requirements'a ekle**

`backend/requirements.txt` içine ekle:
```
yt-dlp>=2024.10
numpy>=2.0
```

- [ ] **Step 2: Dockerfile'a ffmpeg ekle**

`RUN pip install ...` satırından önce:
```dockerfile
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
```

- [ ] **Step 3: İmajı kur ve doğrula**

Run: `docker build -t nux-tone-app:test . && docker run --rm nux-tone-app:test sh -c "ffmpeg -version | head -1 && yt-dlp --version && python3 -c \"import numpy; print(numpy.__version__)\""`
Expected: üçü de sürüm basar, hata yok.

- [ ] **Step 4: Mevcut testler yeşil**

Run: `python3 -m pytest backend/tests -q` ve `npm --prefix frontend test`
Expected: mevcut suite PASS (regresyon yok).

- [ ] **Step 5: Ship**

Run: `sh scripts/sandbox-ship.sh` (vault kökünde)

### Task 2: Faz 0 spike — gerçek şarkı segmenti dinlemesi (KAPI)

**Files:**
- Create: `docs/superpowers/spike-2026-12-08-song-listen.md`

**Interfaces:**
- Consumes: Task 1 imajı (`nux-tone-app:test`), sunucudaki Google anahtarı (konteyner içinde çözülür; sohbete çıkmaz), doğru 24-bit decode + filtre + RMS normalize reçetesi (bu plandan önce ölçüldü).
- Produces: kapı kararı: analiz kalitesi + maliyet/süre rakamları. Kapı geçmezse plan durur, model/rota yeniden değerlendirilir.

- [ ] **Step 1: Spike betiğini yaz (tek kullanımlık, repoya girmez)**

Sunucu konteynerinde geçici betik: kullanıcı seçimi 2 şarkıdan (biri clean ağırlıklı, biri distorsiyonlu) yt-dlp ile ilk 45 sn ses indir → ffmpeg ile 16 kHz mono wav → RMS -18 dB normalize → `gemini-3.5-flash` generateContent (inline_data) ile karakter analizi.

- [ ] **Step 2: Koş ve raporla**

Rapora yaz: her şarkı için modelin karakter tarifi, usageMetadata (audio token sayısı), süre, 503/timeout var mı, tarif şarkının bilinen karakteriyle uyuyor mu (kullanıcı kulak kapısı).

- [ ] **Step 3: Kapı kararı**

Kriter: iki şarkıda da karakter (temiz/kirli, tempo hissi, efekt varlığı) doğru sınıfta. Geçmezse dur; geçerse Task 3'e devam. Rapor dosyası ship'lenir.

### Task 3: Ses hazırlığı — `backend/audio_prep.py`

**Files:**
- Create: `backend/audio_prep.py`
- Test: `backend/tests/test_audio_prep.py`

**Interfaces:**
- Produces:
  - `prepare(wav_or_url_path: str, workdir: Path) -> PreparedAudio` — ffmpeg ile segmentleri 16 kHz mono wav yapar, RMS'i -18 dB'a normalize eder.
  - `dsp_features(wav_path: Path) -> dict` — `{"tempo_bpm": float|None, "rms_db": float, "band_energy": {"low":..,"mid":..,"high":..}, "spectral_centroid_hz": float}`.
  - `PreparedAudio` alanları: `segments: list[Path]`, `source_title: str|None`.

- [ ] **Step 1: Kırık testi yaz**

```python
def test_prepare_24bit_decodes_via_ffmpeg(tmp_path):
    src = make_wav_24bit(tmp_path, freq=440, seconds=2)  # sine 440 Hz, 24-bit
    out = audio_prep.prepare(str(src), tmp_path)
    assert out.segments and out.segments[0].exists()
    feats = audio_prep.dsp_features(out.segments[0])
    assert feats["rms_db"] == pytest.approx(-18.0, abs=2.0)

def test_tempo_click_track(tmp_path):
    src = make_click_track(tmp_path, bpm=120, seconds=8)
    out = audio_prep.prepare(str(src), tmp_path)
    feats = audio_prep.dsp_features(out.segments[0])
    assert feats["tempo_bpm"] == pytest.approx(120, rel=0.08)
```

- [ ] **Step 2: Koş, kırmızı gör**

Run: `pytest backend/tests/test_audio_prep.py -v`
Expected: FAIL (modül yok).

- [ ] **Step 3: Uygula**

Tek decode yolu ffmpeg: URL ise önce `yt-dlp -x --audio-format wav` ile indir, sonra `ffmpeg -i <src> -vn -ar 16000 -ac 1 -f wav <out>`; seviye: önce `volumedetect` parse, sonra `volume=<gain>dB` ikinci geçiş. Segment seçimi: tüm dosya ≤ 60 sn ise tek segment; değilse en gürültülü 45 sn penceresi + ilk 15 sn (iki segment). Tempo: onset zarfı otokorelasyonu (numpy), aralık 40–200 BPM dışı None.

- [ ] **Step 4: Yeşil gör, ship**

Run: `pytest backend/tests/test_audio_prep.py -v`
Expected: PASS.

### Task 4: Job altyapısı — `backend/jobs.py` + uçlar

**Files:**
- Create: `backend/jobs.py`
- Modify: `backend/app.py`
- Test: `backend/tests/test_jobs_api.py`

**Interfaces:**
- Consumes: Task 3'ün `prepare`/`dsp_features` (aşamalar ileride bağlanır; bu görevde aşama fonksiyonları parametredir).
- Produces:
  - `jobs.create(kind: str, payload: dict) -> str` (job id)
  - `jobs.get(job_id: str) -> dict` — `{"id","status": queued|running|done|error,"stage","result","error","created_at","updated_at"}`
  - `POST /api/analyze` `{youtube_url?, file?}` → `{"job_id": ...}` (202)
  - `GET /api/jobs/{id}` → job kaydı

- [ ] **Step 1: Kırık testi yaz**

```python
def test_analyze_creates_job_and_completes(client_with_stubs):
    r = client_with_stubs.post("/api/analyze", json={"youtube_url": "https://youtu.be/dQw4w9WgXc0"}, auth=AUTH)
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    job = client_with_stubs.get(f"/api/jobs/{job_id}", auth=AUTH).json()
    assert job["status"] in ("running", "done")

def test_job_error_is_reported(client_with_failing_stage):
    ...
    assert job["status"] == "error" and job["error"]
```

- [ ] **Step 2: Koş, kırmızı gör**

Run: `pytest backend/tests/test_jobs_api.py -v`
Expected: FAIL (uçlar yok).

- [ ] **Step 3: Uygula**

Job kaydı `/data/jobs/<id>.json` (DATA_DIR altında); aşama ilerlemesi dosyaya işlenir; arka plan `asyncio.create_task`. YouTube edinme bu görevde stub parametresiyle (gerçek yt-dlp çağrısı Task 3'ün prepare akışına Task 6'da bağlanır). Süre aşımı: job başına 600 sn, aşarsa `error: "timeout"`.

- [ ] **Step 4: Yeşil gör, ship**

### Task 5: Google dinleme istemcisi — `backend/google_listen.py`

**Files:**
- Create: `backend/google_listen.py`
- Test: `backend/tests/test_google_listen.py`

**Interfaces:**
- Produces:
  - `analyze(wav_path: Path, context: dict) -> dict` — şema: `{"instruments": [str], "playing": "clean|crunch|lead|mixed", "gain_character": "low|medium|high", "effects": {"delay": bool, "reverb": str, "mod": bool}, "tempo_feel": str, "eq_character": str, "bpm_estimate": int|None, "confidence": float, "summary": str}`
  - `GoogleListenError` istisnası (anahtar yok / 503 aşıldı / bozuk yanıt).

- [ ] **Step 1: Kırık testi yaz**

```python
def test_analyze_builds_inline_audio_request(monkeypatch):
    captured = {}
    def fake_post(url, json=None, headers=None, **kw):
        captured["url"] = url; captured["json"] = json; captured["headers"] = headers
        return FakeResp(200, ok_payload())
    monkeypatch.setattr(google_listen.httpx, "post", fake_post)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    out = google_listen.analyze(Path("seg.wav"), {"title": "X"})
    part = captured["json"]["contents"][0]["parts"][1]
    assert part["inline_data"]["mime_type"] == "audio/wav"
    assert captured["json"]["generationConfig"]["responseMimeType"] == "application/json"
    assert out["playing"] in ("clean", "crunch", "lead", "mixed")

def test_missing_key_fails_loud(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(google_listen.GoogleListenError):
        google_listen.analyze(Path("seg.wav"), {})
```

- [ ] **Step 2: Koş, kırmızı gör**

Run: `pytest backend/tests/test_google_listen.py -v`
Expected: FAIL.

- [ ] **Step 3: Uygula**

REST: `POST https://generativelanguage.googleapis.com/v1beta/models/{GOOGLE_LISTEN_MODEL=gemini-3.5-flash}:generateContent`, başlık `x-goog-api-key`. İstek gövdesi: metin talimatı (yalnız duyulanı tarif et, karakter alanları) + `inline_data`. `generationConfig.responseMimeType="application/json"` + `responseSchema` (yukarıdaki şema). Timeout 240 sn; 503'te bir kez 20 sn bekleyip yeniden dene; hâlâ 503 ise `GoogleListenError`. Yanıtta `usageMetadata` varsa sonuca `usage` olarak ekle (maliyet göstergesi).

- [ ] **Step 4: Yeşil gör, ship**

### Task 6: İki turlu üretim bağlantısı

**Files:**
- Modify: `backend/llm.py`
- Modify: `backend/app.py`
- Test: `backend/tests/test_analyze_generate.py`

**Interfaces:**
- Consumes: Task 3 `dsp_features`, Task 5 `analyze`, mevcut `llm.generate(prompt, base_tone, model, youtube)`.
- Produces: `llm.analyze_and_generate(prompt, audio_wav, dsp, youtube, base_tone, model) -> (tone, analysis_dict)`; `/api/generate` gövdesine isteğe bağlı `job_id` kabulü: hazır analizden spec üretir.

- [ ] **Step 1: Kırık testi yaz**

```python
def test_two_stage_uses_listen_analysis(monkeypatch):
    monkeypatch.setattr(google_listen, "analyze", lambda *a, **k: fake_analysis())
    tone, analysis = llm.analyze_and_generate("metal", wav, dsp, None, None, None)
    assert analysis["playing"] == "crunch"  # stub değeri spec'e işlenir

def test_listen_failure_falls_back_with_warning(monkeypatch):
    monkeypatch.setattr(google_listen, "analyze", boom-GoogleListenError)
    # eski yol (başlık+tarif) çalışır, sonuçta warning="dinleme basarısız" var
```

- [ ] **Step 2: Koş, kırmızı gör**

- [ ] **Step 3: Uygula**

Tur 1 çıktısı (analiz JSON + DSP) sistem promptuna ek bağlam olarak girer; tur 2 mevcut `generate` gövdesini kullanır (validate + tek retry korunur). Dinleme hatası: eski yol + `warning` alanı. Job sonucu `result` içine `{tone, analysis}` yazılır.

- [ ] **Step 4: Yeşil gör, ship**

### Task 7: Frontend analiz paneli

**Files:**
- Modify: `frontend/src/App.jsx`
- Test: `frontend` mevcut testleri + build

**Interfaces:**
- Consumes: `POST /api/analyze` (Task 4), `GET /api/jobs/{id}`, `/api/generate {job_id}` (Task 6).

- [ ] **Step 1: Paneli ekle**

Mevcut YouTube satırının yanına "Şarkıyı dinle ve analiz et" düğmesi + dosya seçimi; iş sürerken aşama metni ("ses indiriliyor → analiz ediliyor → ton üretiliyor"), bitince analiz özeti kartı (oynama şekli, gain karakteri, efektler, güven) ve "Tonu uygula" ile editöre yazma. Hata durumunda job `error` metni aynen gösterilir.

- [ ] **Step 2: Build + testler**

Run: `npm --prefix frontend test && npm --prefix frontend run build`
Expected: PASS.

- [ ] **Step 3: Ship**

### Task 8: Canlıya alma ve kulak kapıları

**Files:**
- Modify: `docker-compose.yml` (gerekirse; varsayılan: dokunma)
- Sunucu: `~/nux-tone-app/.env` → `GOOGLE_API_KEY` (sunucuda yazılır, sohbete girmez)

**Interfaces:**
- Consumes: Task 1–7.

- [ ] **Step 1: Anahtarı sunucuya yaz**

OmniRoute'taki Google anahtarı sunucuda çözülüp nux-tone `.env`'ine yazılır (değer hiçbir çıktıya/log'a basılmaz). `.env` vault'a girmez; public sync'te zaten kapsam dışı.

- [ ] **Step 2: İmajı yeniden kur, konteyneri ayağa kaldır**

Sunucuda proje dizininde compose build/up; `/api/health` 200 ve yeni uçların Basic auth ile 200/202 döndüğünü doğrula.

- [ ] **Step 3: Kulak kapısı (kullanıcıda)**

3 şarkı: clean ağırlıklı, lead'li, metal. Her birinde: analiz özeti karakterle uyuyor mu, spec cihaza import edilince şarkıya yakın mı? Sonuç rapora (Task 2 dosyası) işlenir; uyumsuzlukta eşleme/sınıf aralıkları bu turda düzeltilir, düzelmezse B halkasına devredilir.

- [ ] **Step 4: Ship + public sync**

Vault ship; proje değiştiyse `deploy/sync-vault-to-github.sh` ile GitHub'a gönder, scrub çıktısını doğrula.

---

## Kapsam dışı (bu planın ardından ayrı planlar)

- **B1:** preview offline render vs şarkı segmenti spektrum karşılaştırması + sınırlı otomatik rötuş döngüsü.
- **B2:** cihaz kaydı kalibrasyon halkası (standart DI + kullanıcı kaydı → kalibrasyon tabloları).
