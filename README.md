# MG-101 Ton Lab

Kişisel NUX MG-101 ton tasarımcısı. Sunucuda Docker/CasaOS ile çalışır; tarayıcıdan
ton tarif edersin, ücretsiz LLM öneriyi JSON spec'e çevirir, istersen knob'ları
düzeltirsin ve **8402 byte** `.mg101patch` olarak indirirsin. Dosyayı Windows'ta
QuickTone ile **Import → 7C** yaparsın.

> Sunucu gitar prosesörüne erişemez. Uygulama dosya üretir; cihaza yazma QuickTone
> Import ile yapılır. QuickTone açıkken MIDI portu kilitli olduğu için doğrudan
> MIDI yolu kullanılmaz.

## Canlı (2026-12-05)

- URL: `http://<tailnet-ip>:8102` (tailnet) veya `http://<lan-ip>:8102` (LAN)
- **Önizleme için HTTPS:** `https://<tailnet-host>:8443` (tailnet). Tarayıcı
  ses motoru (AudioWorklet) yalnız güvenli bağlamda çalışır; LAN HTTP'de önizleme
  düğmesi uyarı gösterir, üretim/indirme çalışmaya devam eder.
- Kullanıcı: `kullanici`; şifre: sunucudaki `~/nux-tone-app/.env` içinde
  (kurulum çıktısında `password=...` yazdı)
- CasaOS app: `nux-tone`; compose `/var/lib/casaos/apps/nux-tone/docker-compose.yml`
- Sağlık: `GET /api/health` → 200; UI `/` → 200
- Yeniden deploy: `cd ~/nux-tone-app && sh deploy/deploy.sh`
- Şifre değiştirme: `.env` içindeki `APP_PASSWORD` satırını düzelt, sonra
  `docker compose up -d`

**Doğrulanan:** backend `16 passed` pytest; UI'de gerçek LLM ile ton üretimi
(`beam-contributor`), YouTube link-only üretim (başlık/kanal), `.mg101patch` indirme
**8402 byte**, kütüphaneye kaydetme, kütüphane listesi; frontend `56/56` test ve
build yeşil. Yaklaşık zincirin tarayıcıda kulakla doğrulaması bekliyor.

**Ücretsiz model:** varsayılan `beam-contributor`; Ayarlar'dan
`iceman-contributor-free` seçilebilir. İkisi de OpenCode Go üzerinde **0 maliyet**.
Prompt/çıktı sağlayıcı tarafından eğitim/iyileştirme için kullanılabilir; hassas
metin yazma.

## Ne var?

- **Tone Üret:** doğal dil → ücretsiz OpenCode Go modeli (`beam-contributor` /
  `iceman-contributor-free`) → ton spec'i. Model yoksa/başarısızsa hazır tarif.
- **YouTube linki:** video başlığı/kanalı oEmbed ile çekilir ve LLM'e referans verilir.
  Ses analizi değil; başlık yanıltıcıysa şarkı adını yaz.
- **Ton Editörü:** 10 blok (P.L, GATE, CMP, EFX, AMP, CAB, EQ, MOD, DLY, RVB),
  model seçimi ve 0–100 knob'lar; fabrika kabinleri varsayılan.
- **Sesi Önizle:** tek panel, tek mod. Yaklaşık zincir: DI → gate → CMP → EFX →
  NAM amfi → kabin IR → EQ → mod → delay → reverb → limiter → master. Gitar
  örneği (DI) otomatik seçilir veya elle değiştirilir. MG-101'in birebir sesi
  değil; ayrıntı aşağıda.
- **Kütüphane:** kaydet, aç, indir, sil.
- **Ayarlar:** fabrika kabini / template (IR) modu, template yükleme, LLM modeli.
- **Yardım:** QuickTone import adımları, format ve port notu.

## Sesi önizleme (yaklaşık)

`Sesi Önizle` paneli **tek moddur**: DI → gate → kompresör → EFX → NAM amfi →
kabin IR → EQ → mod → delay → reverb → limiter → master zincirini kurar. Tonun
AMP/CAB seçimi en yakın NAM capture + kabin IR'ına eşlenir; efektler Web Audio
düğümleriyle yaklaşık olarak modellenir. Sunucu CPU'su kullanılmaz; dosyalar
`/preview/` altından gelir. **MG-101'in kendi DSP'si değildir; karar için değil,
fikir içindir.**

- **Otomatik DI seçimi ve elle geçersiz kılma:** her yeni üretimde / kütüphane
  seçiminde panel prompt + ton adındaki sinyale, sinyal yoksa amfi gain'ine bakarak
  dört örnekten birini seçer. Metin anahtarları sırayla lead → clean → metal →
  crunch; metin yoksa normalize gain ≤0.35 clean, ≤0.65 crunch, üstü metal seçer.
  Clean ailesi amfiler metal'e, high-gain ailesi clean'e zorlanmaz. "Otomatik"
  chip'i otomatik seçime döndürür; dört DI chip'inden biriyle **elle seçim**
  yapılabilir. Elle seçim aynı ton içinde kalır, yeni üretimde otomatik seçime döner.
- **Yaklaşık sınırlar:** gate bir AudioWorklet ile kurulur (HTTPS şart); reverb
  süresi seçilen reverb tipinin IR'ına sabittir, decay knob'ı gerçek IR'da
  duyulmaz; yalnız **A2 uyumlu** NAM capture'ları çalınır; canlı giriş (mikrofon /
  ses arayüzü) yoktur, hazır DI örnekleri kullanılır. EQ katalog frekanslarını
  kullanır; bazı mod/pitch tipleri chorus'a düşer veya desteklenmez ve doğrudan
  geçer. Blok aç/kapa veya model değişiminde zincir yeniden kurulur; knob
  değişiklikleri canlı uygulanır.
- 7 model: Roland JC-120, Fender Deluxe, Vox AC10, Marshall JCM800, Dumble ODS,
  Ampeg V-2, EVH 5153. 25 MG-101 amfisi bunlara eşlenir.
- 4 kabin IR'ı: Mesa 412, Celestion G12, Eminence Governor, Ampeg 8x10. 27 MG-101
  kabini bunlara eşlenir.
- 4 DI örneği: jazz/clean, crunch ritim, thrash ritim (metal), lead.
- Reverb IR'ları: `plate` / `spring` demo dosyaları, `room` / `hall` üretilmiş
  impulse'lar. Kaynak ve lisans: `frontend/public/preview/CREDITS.md`.
- **HTTPS zorunlu:** AudioWorklet güvenli bağlam ister. Tailnet HTTPS adresini
  kullan: `https://<tailnet-host>:8443`. LAN HTTP'de panel uyarı
  gösterir ve AudioContext oluşturulmaz; ton üretimi / indirme çalışmaya devam
  eder. Tailscale serve hedefi:
  `docker exec tailscale tailscale serve --bg --https=8443 http://127.0.0.1:8102`.
- Basic auth istisnası: `/assets/nam-worklet-*` ve `/assets/nam-engine-*` şifresiz
  erişilir, çünkü AudioWorklet modül isteği Basic auth başlığını taşımaz. Diğer tüm
  uçlar korumalıdır.
- `.ir` / `.di` uzantıları bilerek `.wav` değil: IDM tarayıcı eklentisi `.wav`
  isteklerini kesip boş yanıt (204) döndürüyor ve decode'u bozuyor. Dosyalar normal
  48 kHz WAV'dır. Ayrıntı: `frontend/public/preview/CREDITS.md`.
- Final tonu 7C'ye import edip cihazda dinle.

## Yerel geliştirme

```bash
# backend
uv venv --python 3.12 .venv
uv pip install -r backend/requirements.txt
uvicorn app:app --app-dir backend --reload --port 8000
```

```bash
# frontend (ayrı terminal)
cd frontend
npm install
npm run dev
```

Vite `/api` isteklerini `127.0.0.1:8000`'e proxy'ler. Tarayıcı Basic auth sorar;
`.env` yoksa `APP_USERNAME=kullanici`, `APP_PASSWORD=change-me` varsayılır.

## Docker

```bash
docker build -t nux-tone-app:latest .
docker compose up -d
```

Sunucuda gerçek `.env` `~/nux-tone-app/.env`; compose onu okur. Git'e
girmez. Şablon:

```
APP_USERNAME=kullanici
APP_PASSWORD=<güçlü-şifre>
LLM_BASE_URL=https://opencode.ai/inference/go/openai/v1
LLM_API_KEY=<OpenCode Go anahtarı>
LLM_MODEL=beam-contributor
TZ=Europe/Istanbul
```

## API özeti

`GET /api/health` · `GET /api/catalog` · `GET /api/recipes`
`POST /api/generate` · `POST /api/render`
`GET/POST /api/tones` · `GET/PUT/DELETE /api/tones/{id}`
`GET/PUT /api/settings` · `POST/DELETE /api/template`

Tüm uçlar Basic auth ister; `/api/health`, `/icon.svg` ve NAM engine dosyaları
(`/assets/nam-worklet-*`, `/assets/nam-engine-*`) hariç.

## Format / güvenlik

- `.mg101patch` = **8402 byte**; isim 109, BPM 95/96, seçiciler 4-14, zincir 97-108,
  IR 0x82. Renderer `backend/renderer.py`; katalog `backend/catalog/`.
- Import **seçilen slotu kalıcı yazar**; 7C scratch slotu kullan.
- Fabrika kabini modu IR bölgesini sıfırlar; template modu 1A'daki `CT-BOGNA` IR'ini
  korur.
- Önizleme varlıkları (`/preview/models/*.nam`, `/preview/irs/*.ir`,
  `/preview/inputs/*.di`) şifre ister; yalnız NAM engine dosyaları şifresizdir.
- Ücretsiz modeller prompt/çıktıyı eğitim/iyileştirme için kullanabilir; ton
  istekleri hassas değilse sorun değil. Hassas metin yazma.

## Kaynak

Motor ve ton rehberi: `../NUX-MG101-Preset-Uretici/` (`TONES.md`, `PROMPT.md`,
`nux_tone.py`). Katalog `gohyperdev/mg101-studio` (MIT) kaynaklıdır.
