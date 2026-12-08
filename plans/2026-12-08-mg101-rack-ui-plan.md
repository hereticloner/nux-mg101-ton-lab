# MG-101 Ton Lab — Rack UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** MG-101 Ton Lab arayüzünü "pro-audio rack" kimliğine taşımak: süsleri kaldırmak, tek vurgu rengi ve mono tipografiyle sıkı bir editör kurmak, editörü sinyal rayı + parametre paneline bölmek.

**Architecture:** Yalnız frontend. Mevcut React + Vite + düz CSS korunur; yeni bağımlılık yok. Tasarım tokenları `styles.css` içinde CSS değişkenleri olarak tanımlanır, bileşenler bu tokenları kullanır. Editör görünümünde 10 blok kartı yerine seçilebilir bir sinyal rayı ve seçili bloğun parametre paneli render edilir; durum ve API çağrıları değişmez.

**Tech Stack:** React 18, Vite 5, düz CSS, `node --test`.

**Spec:** `specs/2026-12-08-mg101-rack-ui-design.md`

## Global Constraints

- Yalnız `frontend/` altındaki dosyalar değişir. `backend/`, `prompt/`, `Dockerfile`, `docker-compose.yml` dokunulmaz.
- Yeni npm bağımlılığı yok; CSS elle yazılır.
- Türkçe UI metni, İngilizce kod ve yorum.
- `.mg101patch` 8402 byte sözleşmesi değişmez (backend'e dokunulmadığı için).
- `cd frontend && npm test` → mevcut 56 test PASS; `npm run build` başarılı.
- Vault gönderimi yalnız `python3 /opt/data/vault/HraiiELOS/scripts/vault_git_sync.py --vault /opt/data/vault/HraiiELOS --mode ship`. Ham `git add/commit/push` yasak.
- Emoji ikon, sahte donanım süsü (master knob, ızgara, parlayan LED), pill/chip yığını yok.
- Renkler yalnız `:root` tokenlarından; bileşen CSS'inde hard-coded renk yok (opacity/alpha hariç).

## Review Focus

- Uzun model adı ray öğesinde taşar → `min-width:0; overflow:hidden; text-overflow:ellipsis` + `title`.
- AMP gibi 6+ parametreli blok dar ekranda sıkışır → knob ızgarası `repeat(auto-fill, minmax(72px, 1fr))`.
- Bypass edilmiş blok panelde hâlâ etkileşilebilir görünür → tüm kontroller `disabled`, tek soluk stil.
- `sr` bloğunda toggle yok ve parametreler select → panelde select dalı korunur.
- 16 karakterlik ton adı araç çubuğunu iter → sabit genişlik + mono.
- Mobilde ray yatay kaydırılamaz → `overflow-x:auto` + görünür kaydırma.

Not: Bu projede DOM test altyapısı yok (yalnız mantık testleri var). Bu maddeler CSS kuralı + kullanıcı görsel kontrolüyle doğrulanır; DOM testi eklemek ayrı bir karardır ve bu kapsamda değildir.

---

### Task 1: Temel tokenlar ve tipografi

**Files:**
- Modify: `frontend/index.html:8-14`
- Modify: `frontend/src/styles.css:1-33`

**Interfaces:**
- Produces: `:root` değişkenleri `--bg, --panel, --panel-2, --line, --text, --muted, --accent, --ok, --danger`; sonraki tüm tasklar bunları kullanır.
- Produces: `.mono`, `.muted`, `.small`, `.mt` yardımcı sınıfları korunur.

- [ ] **Step 1: Font bağlantısını değiştir**

`index.html` içindeki Google Fonts linkini IBM Plex ile değiştir:

```html
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet" />
```

`<meta name="theme-color">` değerini `#0B0B0B` yap.

- [ ] **Step 2: `:root` tokenlarını yaz**

`styles.css` başındaki `:root` bloğunu tasarım dokümanındaki tabloyla değiştir: `--bg:#0B0B0B; --panel:#111113; --panel-2:#17171A; --line:#26262A; --text:#E7E4DE; --muted:#8C877E; --accent:#D09030; --ok:#6FAF7A; --danger:#C24B3A;`. Eski `--amber`, `--amber-2`, `--red`, `--green` adlarını kaldır.

- [ ] **Step 3: Gövde ve başlık ölçeği**

`body` arka planını düz `var(--bg)` yap (radyal gradyanı kaldır), font `"IBM Plex Sans", system-ui, sans-serif`. `h1/h2/h3` için Bebas Neue'i kaldır; ölçek `h1:22px, h2:18px, h3:15px`, `font-weight:600`, harf aralığı `-0.01em`. `.mono` → `"IBM Plex Mono", ui-monospace, monospace`.

- [ ] **Step 4: Eski fontların kalmadığını doğrula**

Run: `cd frontend && grep -rn "Bebas\|Inter\|JetBrains\|--amber\|--red\|--green" index.html src`
Expected: çıktı yok.

- [ ] **Step 5: Build**

Run: `cd frontend && npm run build`
Expected: `✓ built in ...`, hata yok.

---

### Task 2: Kabuk — top bar, sidebar, nav ikonları

**Files:**
- Create: `frontend/src/Icons.jsx`
- Modify: `frontend/src/App.jsx:476-495` (header/nav), `frontend/src/App.jsx:813-822` (`NavBtn`)
- Modify: `frontend/src/styles.css` (`.topbar`, `.sidebar`, `.nav-btn`, `.brand*`, `.led`, `.status-pill`, `.nav-bar`)

**Interfaces:**
- Produces: `Icons.jsx` → `export function BoltIcon({size=16})`, `LibraryIcon`, `SettingsIcon`, `HelpIcon`; her biri tek bir `<svg>` döndürür (`stroke="currentColor"`, `strokeWidth 1.5`, `fill none`, `aria-hidden`).
- `NavBtn` imzası korunur: `NavBtn({ id, label, view, setView, Icon })` (`icon` string yerine `Icon` bileşeni).

- [ ] **Step 1: `Icons.jsx` yaz**

Dört ince çizgi ikon: şimşek (Üret), kitap/kutu (Kütüphane), dişli (Ayarlar), soru işareti (Yardım). Her biri `24×24 viewBox`, `size` prop'u ile ölçeklenir.

- [ ] **Step 2: Nav'ı değiştir**

`App.jsx`'te `<NavBtn ... icon="⚡" />` → `<NavBtn ... Icon={BoltIcon} />` (dördü de). `NavBtn` içinde `<span className="nav-icon">{icon}</span>` → `<Icon size={16} />`.

- [ ] **Step 3: Kabuk CSS'i**

Topbar 52px, gradyan yok, `border-bottom:1px solid var(--line)`. `.brand-text` mono 13px uppercase `MG-101` + `TON LAB` ayrı soluk span. `.led` ve `.status-pill` kaldır; sağda düz `font-size:12px; color:var(--muted)` model metni ve tek 6px durum noktası. Sidebar 200px, gradyan yok; `.nav-btn` 12px metin, aktif öğe `border-left:2px solid var(--accent)` ve `background:transparent`; `.nav-bar` kaldır.

- [ ] **Step 4: Doğrula**

Run: `cd frontend && grep -rn "⚡\|◈\|⚙\|nav-bar\|status-pill" src`
Expected: çıktı yok.

- [ ] **Step 5: Build**

Run: `cd frontend && npm run build`
Expected: başarılı.

---

### Task 3: Ortak yüzeyler — düğme, input, chip, toggle, toast, panel

**Files:**
- Modify: `frontend/src/styles.css` (`.btn*`, `.input`, `.chip*`, `.toggle*`, `.toast*`, `.panel`, `.loading-bar`, `.spinner`)

**Interfaces:**
- Produces: mevcut sınıf adları korunur (`btn primary/secondary/ghost/small/danger`, `input`, `chip`, `toggle on/off`, `toast-*`, `panel`) ki JSX değişmesin.

- [ ] **Step 1: Düğmeler**

`border-radius:4px`; birincil `background:var(--accent); color:#141210; border-color:transparent`; ikincil `background:transparent; border:1px solid var(--line)`; hayalet `border:0; color:var(--muted)`. Hover yalnız kenarlık/parlaklık değişimi, gölge yok.

- [ ] **Step 2: Input ve chip**

`input/select/textarea`: `background:#0E0E10; border:1px solid var(--line); border-radius:4px`; odak `border-color:var(--accent); outline:none`. Genel `:focus-visible` için `outline:1px solid var(--accent); outline-offset:2px`. `.chip`: `border-radius:4px; background:transparent; border:1px solid var(--line); font-size:12px`.

- [ ] **Step 3: Toggle, toast, panel**

Toggle 34×18, `border-radius:2px`, thumb 12×12 kare; açıkken `background:var(--accent)`. Toast `border-radius:4px`, sol kenar 2px tür rengi. Panel `background:var(--panel); border:1px solid var(--line); border-radius:4px; padding:18px`.

- [ ] **Step 4: Pill kalmadığını doğrula**

Run: `cd frontend && grep -n "999px\|border-radius: 6px" src/styles.css`
Expected: yalnız izin verilen küçük öğeler (nokta, spinner) veya boş.

- [ ] **Step 5: Build**

Run: `cd frontend && npm run build`
Expected: başarılı.

---

### Task 4: Knob yeniden tasarımı

**Files:**
- Modify: `frontend/src/Knob.jsx`
- Modify: `frontend/src/styles.css` (`.knob*`)

**Interfaces:**
- Consumes: `Knob({ label, value, min=0, max=100, onChange, disabled })` imzası **aynı kalır** (`BlockPanel` buna bağlı).
- Produces: aynı imza; davranış (range input, klavye, sürükleme) korunur.

- [ ] **Step 1: SVG geometrisini sadeleştir**

`size=56`, `r=19`, yay `-135°..135°`, iz `stroke:var(--line)`, değer yayı `stroke:var(--accent)`, kalınlık 2. Merkez `circle r=13 fill:#0E0E10 stroke:var(--line)`, gösterge `line` 1.5px `stroke:var(--text)` ve merkez noktası 2px. Renkler hex yerine token/tek nötr.

- [ ] **Step 2: Etiket ve değer**

`.knob-value` mono 12px `var(--text)`; `.knob-label` 10px uppercase `var(--muted)`, tek satır `ellipsis`.

- [ ] **Step 3: Davranışı koru**

`input.knob-input` range overlay aynı kalır; `aria-label` korunur.

- [ ] **Step 4: Test + build**

Run: `cd frontend && npm test && npm run build`
Expected: 56 test PASS, build başarılı.

---

### Task 5: Editör — sinyal rayı + parametre paneli

**Files:**
- Create: `frontend/src/SignalRail.jsx`
- Create: `frontend/src/BlockPanel.jsx` ( `BlockCard.jsx`'in gövdesinden)
- Delete: `frontend/src/BlockCard.jsx`
- Modify: `frontend/src/App.jsx:156-180` (state), `:540-640` (editör markup)
- Modify: `frontend/src/styles.css` (`.chain`, `.block-card*`, `.amp-strip*`, `.master-knob*`, `.grille`)

**Interfaces:**
- Consumes: `UI_ORDER`, `BLOCK_LABELS`, `blockMap`, `tone`, `updateBlock`, `updateKnob` (App içinden).
- Produces: `SignalRail({ order, labels, blocks, selected, onSelect })` → `<nav role="tablist" aria-label="Sinyal zinciri">`; her öğe `<button role="tab" aria-selected={...}>` ve içinde `label`, kısa model adı, açık/kapalı noktası.
- Produces: `BlockPanel({ id, label, def, block, onToggle, onModel, onKnob })` → `BlockCard` ile aynı prop'lar.
- Produces: App state `const [selectedBlock, setSelectedBlock] = useState("amp")`.

- [ ] **Step 1: `SignalRail.jsx` yaz**

`order.map`: aktif stil `selected === id`. Model adı `block?.model` yoksa ilk model adı; `title` ile tam ad. `on:false` ise nokta soluk, değilse `var(--accent)`.

- [ ] **Step 2: `BlockPanel.jsx` yaz**

`BlockCard.jsx`'i kopyala; `article.block-card` yerine `section.block-panel`; başlıkta büyük blok adı ve toggle; model select ve knob/select ızgarası aynı mantıkla. Bypass'ta tüm kontroller `disabled`.

- [ ] **Step 3: App'e bağla**

Editör bölümünde amp-strip bloğunu sil. `<div className="chain">` yerine:

```jsx
<SignalRail order={UI_ORDER} labels={BLOCK_LABELS} blocks={tone.blocks || {}} selected={selectedBlock} onSelect={setSelectedBlock} />
<BlockPanel id={selectedBlock} label={BLOCK_LABELS[selectedBlock] || selectedBlock.toUpperCase()} def={blockMap[selectedBlock]} block={tone.blocks?.[selectedBlock] || {}} onToggle={...} onModel={...} onKnob={...} />
```

`onToggle/onModel/onKnob` mevcut `updateBlock`/`updateKnob` çağrılarının aynısı.

- [ ] **Step 4: CSS**

Ray: `display:flex; overflow-x:auto; gap:1px; border:1px solid var(--line); background:var(--panel)`. Ray öğesi: `flex:0 0 auto; min-width:96px; padding:10px 12px; text-align:left; border:0; border-right:1px solid var(--line); background:transparent`. Seçili: `background:var(--panel-2); box-shadow:inset 0 -2px 0 var(--accent)`. Model adı 11px mono, tek satır ellipsis. Panel: `margin-top:12px; border:1px solid var(--line); background:var(--panel)`. Knob ızgarası `repeat(auto-fill, minmax(72px, 1fr))`. `.amp-strip`, `.master-knob`, `.grille` kurallarını sil.

- [ ] **Step 5: Süslerin gittiğini doğrula**

Run: `cd frontend && grep -rn "amp-strip\|master-knob\|grille\|BlockCard" src`
Expected: çıktı yok.

- [ ] **Step 6: Test + build**

Run: `cd frontend && npm test && npm run build`
Expected: 56 test PASS, build başarılı.

---

### Task 6: Üret görünümü

**Files:**
- Modify: `frontend/src/App.jsx:498-540`
- Modify: `frontend/src/styles.css` (`.hero*`, `.prompt*`, `.youtube*`, `.chips`, `.eyebrow`)

- [ ] **Step 1: Başlığı ve hiyerarşiyi sadeleştir**

`<h1>Bugün hangi ton?</h1>` → `<h1>Yeni ton</h1>`; hero alt metni tek satır: "Tarz, dönem, gitar veya referans yaz." Prompt alanı ilk odak; örnek chip'ler prompt'un altında.

- [ ] **Step 2: CSS**

`.hero` için `border-bottom` korunur ama `padding:18px 0 14px`; `h1` 22px; `.prompt-input` `min-height:84px`, odak halkası tek 1px `var(--accent)`. Ton adı girişi `max-width:180px; font-family:var(--mono)` sabitlenir. `.youtube-badge` pill değil düz mono etiket; `.chips` `gap:6px`.

- [ ] **Step 3: Build**

Run: `cd frontend && npm run build`
Expected: başarılı.

---

### Task 7: Kütüphane, Ayarlar, Yardım

**Files:**
- Modify: `frontend/src/App.jsx:651-805`
- Modify: `frontend/src/styles.css` (`.tone-*`, `.settings-grid`, `.help-grid`, `.radio-*`, `.template-*`, `.status-line`, `.help-list`, `.empty`)

- [ ] **Step 1: Başlıkları düzle**

Her görünümde `eyebrow` + `h2` ikilisi yerine tek mono üst etiket (`KÜTÜPHANE`, `AYARLAR`, `YARDIM`) ve küçük `h2`. `Yenile` düğmesi başlık hizasında kalır.

- [ ] **Step 2: Kartları sadeleştir**

Tone kartı: `border-radius:4px`, gradyan yok, meta mono 11px; eylemler tek satır `btn small`. Radio kartları: seçiliyken yalnız `border-color:var(--accent)` + sol 2px çizgi. Yardım listeleri aynı içerikle düz metin.

- [ ] **Step 3: Build**

Run: `cd frontend && npm run build`
Expected: başarılı.

---

### Task 8: Responsive ve son doğrulama

**Files:**
- Modify: `frontend/src/styles.css:780-817` (media query'ler)

- [ ] **Step 1: Kırılımları güncelle**

1200: knob ızgarası daralır. 900: sidebar yatay şerit (mevcut davranış korunur), ray yatay kaydırılır, panel tek sütun. 560: topbar 48px, `h1` 20px, ray öğesi `min-width:84px`, düğmeler tam genişlik.

- [ ] **Step 2: Tüm testler**

Run: `cd frontend && npm test`
Expected: `# pass 56` (veya mevcut toplam), `# fail 0`.

- [ ] **Step 3: Build**

Run: `cd frontend && npm run build`
Expected: başarılı; `dist/` üretilir.

- [ ] **Step 4: Gönder**

Run: `python3 /opt/data/vault/HraiiELOS/scripts/vault_git_sync.py --vault /opt/data/vault/HraiiELOS --mode ship`
Expected: `shipped` (commit + push) veya `nothing to ship`.

- [ ] **Step 5: Kullanıcı kontrolü**

Canlı adresi (`http://<lan-ip>:8102`) aç, dört görünümü gez, ray + panel etkileşimini dene. Sonuç kullanıcıdan alınır.
