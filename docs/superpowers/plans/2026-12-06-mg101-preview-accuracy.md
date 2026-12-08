# MG-101 Önizleme Doğruluğu (Hibrit) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** MG-101 Ton Lab önizlemesini tüm bloklarla yaklaşık duyulabilir hale getirmek; kullanıcı kendi `.nam`/`.ir` dosyasını yükleyip eşlenen capture ile A/B yapabilsin.

**Architecture:** Faz 1 mevcut `T3kPlayer` üzerinde kalır (dosya yükleme + A/B). Faz 2, `neural-amp-modeler-wasm/engine` API'siyle (`NamEngine.attach`) kendi Web Audio zincirimizi kurar: DI → kompresör → overdrive → NAM → kabin → EQ → mod → delay → reverb → limiter → master. Backend'e dokunulmaz.

**Tech Stack:** React 18, Vite 5, Web Audio API, `neural-amp-modeler-wasm` 3.3 (`engine` export), Node yerleşik test runner (`node --test`).

**Spec:** `docs/superpowers/specs/2026-12-06-mg101-preview-accuracy-design.md`

## Global Constraints

- Yeni npm bağımlılığı yok; test için Node'un `node --test`'i kullanılır.
- `backend/`, `Dockerfile`, `docker-compose.yml`, `prompt/`, `backend/renderer.py` değişmez.
- Türkçe arayüz metni, İngilizce kod/yorum.
- Önizleme her yerde "yaklaşık" olarak etiketlenir; MG-101'in birebir sesi olduğu iddia edilmez.
- AudioWorklet yalnız güvenli bağlamda: HTTPS yoksa uyarı gösterilir, çökmez.
- NAM yalnız A2 `SlimmableContainer`; eski dosya Türkçe hata verir.
- Vault'ta ham `git add/commit/push` yasak; iş sonunda `python3 scripts/vault_git_sync.py --mode ship`.

## Review Focus

1. **HTTPS olmayan LAN HTTP** → Zincir önizleme uyarı gösterip çalışmaya devam etmeli, boş ekran/hata olmamalı.
2. **A2 olmayan veya bozuk `.nam`** → Türkçe hata; oynatıcı kilitlenmemeli, sonraki deneme çalışmalı.
3. **Tüm bloklar kapalı / amfi bypass** → Ses kuru sinyal olarak geçmeli, sessizlik olmamalı.
4. **Tüm knoblar 100 + master 100** → Çıkışta limiter sert kırpmayı engellemeli.
5. **Uzun veya stereo IR** → Convolver kanal sayısını kabul etmeli, seviye atlamamalı.

---

### Task 1: Frontend test koşucusu + previewMap saf fonksiyonları

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/src/previewMap.js`
- Create: `frontend/src/previewMap.test.js`

**Interfaces:**
- Consumes: mevcut `previewSelection(tone)`.
- Produces: `buildPreviewAssets(sel, { userModel = null, userIr = null, ab = false } = {}) -> { models: [{name,url,default}], irs: [{name,url,default}] }`.

- [ ] **Step 1: package.json'a test koşucusunu ekle**

`"type": "module"` ve `"scripts.test": "node --test src"` ekle. Vite 5 ESM config ile uyumludur.

- [ ] **Step 2: Başarısız testleri yaz** (`frontend/src/previewMap.test.js`)

```js
import test from "node:test";
import assert from "node:assert/strict";
import { previewSelection, buildPreviewAssets } from "./previewMap.js";

test("bilinen amfi ve kabin eşlenir", () => {
  const sel = previewSelection({ blocks: { amp: { model: "BRIT 800" }, cab: { model: "GREEN 412" } } });
  assert.equal(sel.ampKey, "jcm");
  assert.equal(sel.irKey, "celestion");
});

test("gözden geçirilmiş özel eşlemeler korunur", () => {
  const bass = previewSelection({ blocks: { amp: { model: "BASS MATE" }, cab: { model: "JAZZ 212" } } });
  assert.equal(bass.ampKey, "ampeg");
  assert.equal(bass.irKey, "ampeg");
  const jazz = previewSelection({ blocks: { amp: { model: "JAZZ CLEAN" }, cab: { model: "TWIN 212" } } });
  assert.equal(jazz.ampKey, "jc");
});

test("bilinmeyen model varsayılana düşer", () => {
  const sel = previewSelection({ blocks: { amp: { model: "YOK" }, cab: { model: "YOK" } } });
  assert.equal(sel.ampKey, "jcm");
  assert.equal(sel.irKey, "mesa");
});

test("A/B kullanıcı modelini varsayılan yapar", () => {
  const sel = previewSelection({ blocks: {} });
  const userModel = { name: "my.nam", url: "blob:model" };
  const off = buildPreviewAssets(sel, { userModel, ab: false });
  assert.equal(off.models.find((m) => m.default).url, sel.amp.url);
  const on = buildPreviewAssets(sel, { userModel, ab: true });
  assert.equal(on.models.find((m) => m.default).url, "blob:model");
});
```

- [ ] **Step 3: Testi çalıştır, başarısız olduğunu gör**

Run: `cd frontend && npm test`
Expected: FAIL (`buildPreviewAssets is not a function`).

- [ ] **Step 4: `buildPreviewAssets`'i `previewMap.js` içinde uygula**

Eşlenen listedeki `default` bayraklarını `ab` değişince temizle; kullanıcı dosyası varsa listeye ekle ve `default: ab` ver.

- [ ] **Step 5: Testler geçsin**

Run: `cd frontend && npm test`
Expected: PASS (3 test).

- [ ] **Step 6: Build kontrolü**

Run: `cd frontend && npm run build`
Expected: başarılı.

---

### Task 2: TonePreview — kendi NAM/IR dosyası + A/B

**Files:**
- Modify: `frontend/src/TonePreview.jsx`
- Modify: `frontend/src/styles.css`

**Interfaces:**
- Consumes: Task 1'in `buildPreviewAssets(sel, {...})`'i.
- Produces: `TonePreview({ tone, onClose })` içinde `userModel`, `userIr`, `ab` durumu; `ChainPreview` için ileride aynı dosyalar kullanılacak.

- [ ] **Step 1: Dosya yükleme ve A/B durumunu ekle**

`const [userModel, setUserModel] = useState(null)`, `userIr`, `ab`. `.nam` için `file.text()` + `JSON.parse`; geçersizse `"Bu .nam dosyası geçerli değil."`. `.ir/.wav` için doğrudan `URL.createObjectURL(file)`. Eski blob URL'yi değiştirirken ve unmount'ta `URL.revokeObjectURL` ile bırak.

- [ ] **Step 2: Oynatıcıya ver**

`const assets = buildPreviewAssets(sel, { userModel, userIr, ab })`; `playerTone.assets.models = assets.models`, `irs = [NO_IR, ...assets.irs]`; `key` içine `ab` ve dosya adlarını kat ki değişince yeniden bağlansın.

- [ ] **Step 3: Arayüzü ekle**

Panelde iki dosya girişi (`.nam`, `.ir,.wav`), `A/B` düğmesi (kullanıcı modeli yoksa pasif), "Kendi dosyan yalnız bu oturumda; sunucuya yüklenmez." notu. `styles.css`'e dosya satırı ve A/B düğmesi stilleri.

- [ ] **Step 4: Build kontrolü**

Run: `cd frontend && npm run build`
Expected: başarılı.

- [ ] **Step 5: Elle kontrol**

HTTPS tailnet adresinde paneli aç: dosya seç, A/B geçişinde model adının değiştiğini gör. (Sesli doğrulama kullanıcıda.)

---

### Task 3: chainMap — tonu Web Audio parametrelerine çevir

**Files:**
- Create: `frontend/src/chainMap.js`
- Create: `frontend/src/chainMap.test.js`

**Interfaces:**
- Consumes: `tone` (canonical spec) ve `catalog` (`/api/catalog` payload'ı).
- Produces: `mapChain(tone, catalog) -> { amp, cab, master, cmp, efx, eq, mod, dly, rvb }`; her efekt ya `null` ya `{ on: true, ...sayısal alanlar }`.

**Kesin formüller** (`k(name, fallback=50) = clamp(knobs[name] ?? fallback, 0, 100) / 100`):

| Blok | Alanlar |
|---|---|
| cmp | `threshold = -50 + 40*k("sensitivity"\|"sustain")`, `ratio = 2 + 6*k(...)`, `makeupDb = -6 + 12*k("output"\|"level")`, `attack = 0.003`, `release = 0.25` |
| efx | `drive = 1 + 30*k("distortion"\|"gain"\|"drive")`, `tone = 600 + 7400*k("tone")`, `level = 0.2 + 0.8*k("output"\|"level"\|"vol")` |
| eq | bant başına `gain = (k(param) - 0.5) * 24`; `freq = label "kHz" içeriyorsa parseFloat(label)*1000, değilse parseFloat(label)` |
| mod | `rate = 0.1 + 8*k("rate"\|"speed")`, `depth = k("depth")`, `mix = k("inten"\|"mix"\|"balance")`; tip: `/CHORUS\|CE-\|TRI\|ENSEMBLE\|JET/ → chorus`, `/FLANG/ → flanger`, `/PHAS/ → phaser`, `/TREM/ → tremolo`, aksi chorus |
| dly | `time = 0.05 + 0.65*k("time"\|"rate"\|"d_time")`, `feedback = 0.85*k("repeat"\|"f_back"\|"repeats")`, `mix = 0.5*k("level"\|"mix"\|"echo"\|"inten"\|"d_level")`, `tone = 2000 + 6000*k("tone")` |
| rvb | `decay = 0.3 + 4.5*k("decay")`, `tone = 1000 + 9000*k("tone")`, `mix = 0.8*k("level"\|"mix")` |
| master | `0.8 * k("patch_level", 75)` |

- [ ] **Step 1: Başarısız testleri yaz** (`chainMap.test.js`)

```js
import test from "node:test";
import assert from "node:assert/strict";
import { mapChain } from "./chainMap.js";

const catalog = { blocks: [
  { id: "eq", models: [{ name: "6-EQ", params: [
    { name: "parameter_0", label: "100 Hz" }, { name: "parameter_1", label: "220 Hz" },
    { name: "parameter_2", label: "500 Hz" }, { name: "parameter_3", label: "1.2 kHz" },
    { name: "parameter_4", label: "2.6 kHz" }, { name: "parameter_5", label: "6.4 kHz" },
  ] }] },
  { id: "mod", models: [{ name: "CE-1", params: [{ name: "inten" }, { name: "depth" }, { name: "rate" }] }] },
] };

const tone = { blocks: {
  cmp: { on: true, model: "RED COMP", knobs: { sensitivity: 50, output: 50 } },
  efx: { on: true, model: "T SCREAMER", knobs: { drive: 50, tone: 50, level: 50 } },
  eq: { on: true, model: "6-EQ", knobs: { parameter_0: 50, parameter_1: 75, parameter_2: 25, parameter_3: 50, parameter_4: 50, parameter_5: 50 } },
  mod: { on: true, model: "CE-1", knobs: { inten: 50, depth: 50, rate: 50 } },
  dly: { on: true, model: "ANALOG DELAY", knobs: { time: 50, repeat: 50, mix: 50, tone: 50 } },
  rvb: { on: true, model: "ROOM", knobs: { decay: 50, tone: 50, level: 50 } },
  sr: { knobs: { patch_level: 75 } },
} };

test("kompresör ve drive değerleri", () => {
  const p = mapChain(tone, catalog);
  assert.equal(p.cmp.threshold, -30);
  assert.equal(p.cmp.ratio, 5);
  assert.equal(p.cmp.makeupDb, 0);
  assert.equal(p.efx.drive, 16);
  assert.equal(p.efx.tone, 4300);
});

test("EQ frekansları kHz'i çevirir", () => {
  const p = mapChain(tone, catalog);
  assert.deepEqual(p.eq.bands.map((b) => b.freq), [100, 220, 500, 1200, 2600, 6400]);
  assert.equal(p.eq.bands[1].gain, 6);
  assert.equal(p.eq.bands[2].gain, -6);
});

test("mod, delay, reverb ve master", () => {
  const p = mapChain(tone, catalog);
  assert.equal(p.mod.type, "chorus");
  assert.equal(p.mod.rate, 4.1);
  assert.equal(p.dly.time, 0.375);
  assert.equal(p.dly.feedback, 0.425);
  assert.equal(p.dly.mix, 0.25);
  assert.equal(p.rvb.decay, 2.55);
  assert.equal(p.rvb.mix, 0.4);
  assert.equal(p.master, 0.6);
});

test("kapalı blok null döner", () => {
  const p = mapChain({ blocks: { cmp: { on: false }, sr: {} } }, catalog);
  assert.equal(p.cmp, null);
  assert.equal(p.master, 0.6);
});
```

- [ ] **Step 2: Testi çalıştır, başarısız olduğunu gör**

Run: `cd frontend && npm test`
Expected: FAIL (`mapChain is not a function`).

- [ ] **Step 3: `chainMap.js`'i tablodaki formüllerle uygula**

`clamp`, `k`, `blockDef`, `modelDef` yardımcıları; EQ bantlarını katalogdaki model parametre sırasına göre üret; `on !== true` olan bloklar `null`.

- [ ] **Step 4: Testler geçsin**

Run: `cd frontend && npm test`
Expected: PASS.

---

### Task 4: audioChain — efekt rafları ve saf yardımcılar

**Files:**
- Create: `frontend/src/audioChain.js`
- Create: `frontend/src/audioChain.test.js`

**Interfaces:**
- Consumes: Task 3'ün `mapChain` çıktısı (`params`).
- Produces:
  - `dbToGain(db) -> number`
  - `normalizeIr(buffer) -> void` (yerinde tepe normalizasyonu)
  - `makeReverbImpulse(ctx, seconds, decay) -> AudioBuffer`
  - `createPreRack(ctx, params) -> { input, output, update(params), dispose() }` (cmp → efx)
  - `createPostRack(ctx, params) -> { input, output, update(params), dispose() }` (eq → mod → dly → rvb → limiter → master)

- [ ] **Step 1: Stub AudioContext ve başarısız testleri yaz** (`audioChain.test.js`)

Stub, `createGain/createBiquadFilter/createDelay/createConvolver/createDynamicsCompressor/createWaveShaper/createOscillator/createBufferSource/createBuffer` çağrılarını kaydeden sahte düğümler döndürür; her düğüm `connect` çağrılarını `connections` dizisine yazar.

```js
test("dbToGain ve IR normalizasyonu", () => {
  assert.equal(dbToGain(0), 1);
  assert.ok(Math.abs(dbToGain(6) - 1.995) < 0.01);
  const data = [Float32Array.from([0.1, -0.5, 0.2]), Float32Array.from([0.3, 0.05, -0.1])];
  const buf = { numberOfChannels: 2, getChannelData: (ch) => data[ch] };
  normalizeIr(buf);
  assert.equal(Math.max(...data.flatMap((ch) => [...ch].map(Math.abs))), 1);
});

test("kapalı raf girişten çıkışa doğrudan bağlanır", () => {
  const ctx = makeStubContext();
  const rack = createPreRack(ctx, { cmp: null, efx: null });
  assert.ok(rack.input.connections.includes(rack.output));
});

test("açık efektler beklenen düğümleri kurar", () => {
  const ctx = makeStubContext();
  const rack = createPostRack(ctx, {
    eq: { on: true, bands: [{ freq: 100, gain: 0 }, { freq: 6400, gain: 6 }] },
    mod: null, dly: { on: true, time: 0.375, feedback: 0.425, mix: 0.25, tone: 5000 },
    rvb: null, master: 0.6,
  });
  assert.deepEqual(ctx.created.biquads.map((b) => b.frequency.value), [100, 6400]);
  assert.equal(ctx.created.delays[0].delayTime.value, 0.375);
  assert.equal(ctx.created.gains.at(-1).gain.value, 0.6);
  assert.ok(ctx.created.compressors.length >= 1); // limiter
});
```

- [ ] **Step 2: Testi çalıştır, başarısız olduğunu gör**

Run: `cd frontend && npm test`
Expected: FAIL (`audioChain.js` yok).

- [ ] **Step 3: Yardımcıları ve rafları uygula**

- `dbToGain`: `10 ** (db / 20)`.
- `normalizeIr`: tüm kanalların tepe mutlak değerini bul, `1 / peak` ile ölçekle (peak 0 ise dokunma). Yorum: `// shortcut: peak normalization, not in-band; upgrade if IR levels jump.`
- `makeReverbImpulse`: `seconds * sampleRate` uzunluk, 2 kanal, her örnek `(Math.random()*2-1) * (1 - i/len) ** decay`.
- `createPreRack`: `input → [cmp] → [efx] → output`; kapalı blokta doğrudan bağla. CMP `DynamicsCompressorNode`, EFX `WaveShaperNode` (tanh eğrisi, `drive` ön kazancı) + lowpass + gain.
- `createPostRack`: `input → [eq biquad'ları] → [mod] → [dly] → [rvb] → limiter → master → output`. Mod: `DelayNode` + `OscillatorNode` LFO (chorus/flanger), allpass (phaser), gain LFO (tremolo). Delay: `DelayNode` + feedback gain + lowpass + wet/dry. Reverb: `ConvolverNode` + `makeReverbImpulse`. Limiter: `DynamicsCompressorNode` (threshold -3, ratio 20, attack 0.003).
- `update(params)`: `AudioParam.setTargetAtTime` ile canlı güncelle; `dispose()` tüm düğümleri `disconnect`.

- [ ] **Step 4: Testler geçsin**

Run: `cd frontend && npm test`
Expected: PASS.

---

### Task 5: audioChain çekirdeği — NAM + kabin + DI kaynağı

**Files:**
- Modify: `frontend/src/audioChain.js`

**Interfaces:**
- Consumes: Task 4'ün `createPreRack`/`createPostRack`'i, `normalizeIr`.
- Produces: `createChain(ctx, { modelUrl, irUrl, inputUrl, params }) -> { play(), pause(), update(params), dispose(), nodes }`.

- [ ] **Step 1: `createChain`'i uygula**

`NamEngine.attach(ctx)` → `engine.createNode()`; modeli `fetch(modelUrl).then(r => r.text())` ile al ve `node.loadModel(json)`. IR ve DI için `fetch → arrayBuffer → ctx.decodeAudioData`. Grafik: `BufferSource → preRack → ampNode → ConvolverNode(cab) → postRack → destination`. `params.amp.on === false` ise ampNode atlanır (kuru sinyal geçer); `params.cab.on === false` ise convolver atlanır. `play()` döngülü `BufferSource` başlatır; `pause()` durdurur; `dispose()` kaynağı durdurur, `node.dispose()` çağırır, tüm düğümleri ayırır.

- [ ] **Step 2: Hata mesajlarını Türkçeleştir**

`fetch`/model hatası: `"Model yüklenemedi. NAM dosyası A2 olmalı."`; IR hatası: `"Kabin IR'ı okunamadı."`; DI hatası: `"Örnek gitar kaydı yüklenemedi."`.

- [ ] **Step 3: Build kontrolü**

Run: `cd frontend && npm run build`
Expected: başarılı.

- [ ] **Step 4: Elle kontrol (HTTPS)**

Tarayıcı konsolunda `createChain` ile bir ton aç; `nodes` içinde amp/cab/pre/post/limiter olduğunu doğrula; play/pause sonrası kaynağın durduğunu gör.

---

### Task 6: ChainPreview + sekmeler + App bağlantısı

**Files:**
- Create: `frontend/src/ChainPreview.jsx`
- Modify: `frontend/src/TonePreview.jsx`
- Modify: `frontend/src/App.jsx:625-629`
- Modify: `frontend/src/styles.css`

**Interfaces:**
- Consumes: `chainMap.mapChain(tone, catalog)`, `audioChain.createChain(ctx, {...})`, Task 2'nin `userModel`/`userIr`/`ab` durumu.
- Produces: `TonePreview({ tone, catalog, onClose })`; `ChainPreview({ tone, catalog, userModel, userIr, ab, onClose })`.

- [ ] **Step 1: `ChainPreview.jsx`'i yaz**

HTTPS değilse mevcut uyarı desenini göster. `"Başlat"` düğmesi ilk kullanıcı hareketinde `new AudioContext()` açar, `mapChain` ve `createChain`'i çağırır. `"Duraklat"`, `"Durdur"`, hata kutusu, `"Gate bu sürümde yok."` notu, `"Efektler yaklaşık; MG-101'in birebir motoru değil."` etiketi. Unmount'ta `dispose()`.

- [ ] **Step 2: TonePreview'ı sekmelere böl**

`Basit (amfi+kabin)` / `Zincir (yaklaşık)` sekmesi; dosya girişleri ve A/B her iki sekmede ortak kalır; zincir sekmesi `ChainPreview`'ı lazy yükler.

- [ ] **Step 3: App'ten catalog geçir**

`<TonePreview tone={tone} catalog={catalog} onClose={() => setPreviewOpen(false)} />`.

- [ ] **Step 4: Stilleri ekle**

Sekme, dosya satırı, A/B, hata kutusu stilleri; mevcut koyu stüdyo paletiyle uyumlu.

- [ ] **Step 5: Build ve elle kontrol**

Run: `cd frontend && npm run build`
Expected: başarılı. HTTPS'te her iki sekme açılıyor, zincir çalıyor, LAN HTTP'de uyarı görünüyor.

---

### Task 7: Dokümantasyon + vault ship

**Files:**
- Modify: `README.md`

- [ ] **Step 1: README'yi güncelle**

Önizleme bölümüne: iki mod, kendi NAM/IR dosyası, A/B, zincirde hangi blokların yaklaşık olduğu, gate'in olmadığı, dosyaların oturumluk olduğu.

- [ ] **Step 2: Tüm testler ve build**

Run: `cd frontend && npm test && npm run build`
Expected: PASS + başarılı.

- [ ] **Step 3: Vault'u gönder**

Run: `cd /vault && python3 scripts/vault_git_sync.py --mode ship`
Expected: temiz gönderim (ham git yok).

---

### Task 8: Sunucuya deploy + canlı doğrulama

**Files:** yok (komutlar).

- [ ] **Step 1: Kaynağı sunucudaki kopyaya aktar**

Run:
```bash
cd "/vault/🏰 300-Projects/NUX-MG101-Ton-App"
tar cf - --exclude node_modules --exclude data . | ssh home 'tar xf - -C ~/nux-tone-app'
```

- [ ] **Step 2: Deploy et**

Run: `ssh home 'cd ~/nux-tone-app && sh deploy/deploy.sh'`
Expected: `health=200`.

- [ ] **Step 3: Canlı doğrulama**

`https://<tailnet-host>:8443` adresinde: basit önizleme çalışıyor; kendi `.nam`/`.ir` dosyası yükleniyor; A/B geçiyor; zincir önizlemesi çalıyor; LAN HTTP'de uyarı görünüyor.

---

## Execution Handoff

Tavsiye: **Native** (bu oturumda ben uygularım). Görevler birbirine bağımlı ve sesin son doğrulaması ancak kullanıcının kulağıyla yapılabilir; her görev için ayrı subagent + reviewer maliyeti bu işin boyuna göre fazla.
