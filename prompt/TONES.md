# NUX MG-101 — Ton Rehberi

Kaynak: `tools/catalog/effects-catalog.json` (QuickTone'dan çıkarıldı; model ID'leri ve
parametre adları oradan). Değerler **0–100**. Model değişince o blokun knob'ları sıfırlanır:
önce model, sonra knob.

Sinyal zinciri (template): `PL → GATE → CMP → EFX → AMP → CAB/IR → EQ → MOD → DLY → RVB`.
MG-101'de sıra değiştirilebilir; üretilen dosyalar 1A template'inin sırasını korur.

## AMP (25 model)

| ID | Model | Gerçek karşılık | Karakter | Gain aralığı | Cab önerisi |
|---:|---|---|---|---|---|
| 1 | JAZZ CLEAN | Roland JC-120 | parlak, temiz, geniş | 20–40 | JAZZ 212 / TWIN 212 |
| 2 | DELUXE RVB | Fender Deluxe Reverb | sıcak clean / edge | 35–55 | BLACK 112 / TWEED 112 |
| 3 | BASS MATE | Fender Bassman | dolgun crunch | 40–60 | TWEED 410 / GREEN 412 |
| 4 | TWEEDY | Fender Tweed | kirli, sıcak | 45–65 | TWEED 112 / TWEED 410 |
| 5 | TWIN RVB | Fender Twin Reverb | temiz, headroom | 25–45 | TWIN 212 |
| 6 | HIWIRE | Hiwatt | net, sert crunch | 40–60 | GREEN 412 / BRIT 212 |
| 7 | CALI CRUNCH | Mesa California | orta gain, sıcak | 45–65 | CALI 112 |
| 8 | CLASS A15 | Vox AC15 | chime | 40–60 | BLUE 112 |
| 9 | CLASS A30 | Vox AC30 | chime, dolgun | 40–65 | BLUE 212 |
| 10 | PLEXI 100 | Marshall Plexi | klasik rock crunch | 50–70 | GREEN 412 |
| 11 | PLEXI 45 | Marshall Plexi 45 | yumuşak crunch | 45–65 | GREEN 412 |
| 12 | BRIT 800 | Marshall JCM800 | 80s metal | 60–80 | V30 412 / GREEN 412 |
| 13 | 1987X 50W | Marshall 1987x | klasik crunch | 50–70 | GREEN 412 |
| 14 | SLO 100 | Soldano SLO-100 | lead | 55–75 | SLO 412 / V30 412 |
| 15 | FIREMAN HBE | Friedman HBE | modlu Marshall | 55–75 | HBE 412 |
| 16 | DUAL RECT | Mesa Dual Rectifier | modern metal | 65–85 | RECT 412 |
| 17 | DIE VH4 | Diezel VH4 | sıkı modern metal | 65–85 | RECT 412 / V30 412 |
| 18 | VIBRO KING | Fender Vibro-King | clean / blues | 35–55 | VIBRO 212 |
| 19 | BUDDA | Budda | orta gain | 45–65 | BUTQ 212 |
| 20 | MR.Z 38 | Dr. Z Maz 38 | klasik rock | 45–65 | DC 212 |
| 21 | SUPER RVB | Fender Super Reverb | clean | 30–50 | SUPER 212 |
| 22 | BRIT BLUES | Marshall Bluesbreaker | blues crunch | 40–60 | GREEN 412 |
| 23 | MATCH D30 | Matchless DC-30 | chime / rock | 40–60 | DC 212 |
| 24 | BRIT 2000 | Marshall JCM2000 | rock / metal | 55–75 | GREEN 412 / V30 412 |
| 25 | UBER HIGAIN | Bogner Uberschall | modern metal | 70–85 | UBER 412 |

AMP parametreleri modelden modele değişir. Çoğu 6 knob: `gain, bass, middle, treb, pres`
(veya `bright`/`cut`), `level`. Bazıları 5/4/3 knob. `master` = katalogdaki `level`.
`presence` = `pres`; `treble` = `treb`.

## EFX (14 model)

| ID | Model | Karşılık / kullanım |
|---:|---|---|
| 1 | DIST+ | MXR Distortion+; klasik distortion |
| 2 | RC BST | Xotic RC Booster; clean boost + EQ |
| 3 | AC BST | Xotic AC Booster; boost / drive |
| 4 | DIST UNO | Boss DS-1; 80s distortion |
| 5 | T SCREAMER | Ibanez TS; mid boost, amfiyi sıkılaştırır |
| 6 | BLUES DRIVE | Boss BD-2; blues crunch |
| 7 | MORNING DRIVE | JHS Morning Glory; şeffaf overdrive |
| 8 | MODERN DIST | modern distortion |
| 9 | RED DIST | Red Dirt; drive |
| 10 | CRUNCH | crunch |
| 11 | MUF DIST | Big Muff; fuzz |
| 12 | KATANA | clean boost |
| 13 | RED FUZZ | fuzz |
| 14 | TOUCH WAH | auto-wah |

T Screamer ayarı: drive **10–30**, tone **50–60**, level **65–80**. Yüksek gain'de drive'ı
kıs, level'ı yükselt; amfi gain'i ana karakteri verir.

## CAB / IR (27 model)

| ID | Cab | Karakter |
|---:|---|---|
| 1 | JAZZ 212 | parlak, temiz |
| 2 | BLACK 112 | Fender blackface |
| 3 | TWEED 410 | tweed, sıcak |
| 4 | TWEED 112 | tweed, küçük |
| 5 | TWIN 212 | temiz, geniş |
| 6 | CUSTOM 412 | genel 4x12 |
| 7 | CALI 112 | Mesa tarzı |
| 8 | BLUE 112 | Vox Blue |
| 9 | BLUE 212 | Vox Blue 2x12 |
| 10 | GREEN 412 | Greenback; klasik rock |
| 11 | G12L 412 | G12L |
| 12 | T75 412 | G12T-75 |
| 13 | V30 412 | Vintage 30; modern rock/metal |
| 14 | SLO 412 | Soldano |
| 15 | HBE 412 | Friedman |
| 16 | RECT 412 | Rectifier; modern metal |
| 17 | BOTM 412 | bottom-end 4x12 |
| 18 | VIBRO 212 | Vibro-King |
| 19 | EVL 112 | EVH 1x12 |
| 20 | BUTQ 212 | Budda 2x12 |
| 21 | SUPER 212 | Super Reverb |
| 22 | BRIT 212 | Brit 2x12 |
| 23 | DC 212 | Matchless |
| 24 | G12M 412 | Greenback G12M |
| 25 | UBER 412 | Uberschall |
| 26 | YK 412 | ek 4x12 |
| 27 | COLLECTION | kullanıcı IR koleksiyonu; üretilen tonlarda kullanma |

Mikrofonlar: `1 DYN421, 2 S57, 3 U87, 4 R122, 5 R121, 6 C414, 7 C3000, 8 B52`.
Pozisyon: `0 Edge, 1 Middle, 2 Center`. Üretilen tonlarda `microphone=0, position=0`
(varsayılan) bırak; template'teki kullanıcı IR'i (`CT-BOGNA`) sesi belirleyebilir.
Fabrika kabini duymak için `render --clear-ir` kullan.

## Seviye ve efekt kuralları

- **Gate:** clean/crunch 30–45, yüksek gain 55–70; decay 30–35.
- **Comp:** clean için Rose Comp sustain 25–35 / level 50–60; yüksek gain'de kapat.
- **EQ:** sadece gerekliyse aç. 6-EQ `parameter_0..5` = 100 / 220 / 500 / 1.2k / 2.6k / 6.4k Hz.
  V-shape için 60/55/45/45/50/55; mid boost için 50/55/65/60/55/50.
- **Delay:** clean/rock `ANALOG DELAY`; lead `TAPE ECHO`; ambient `DIGI DELAY`.
  Rate/time 25–40, echo/feedback 30–40, intensity/level 20–30.
- **Reverb:** crunch/metal `ROOM` level 10–20; lead `PLATE` 15–25; blues `SPRING` 15–25;
  ambient `SHIMMER` mix 25–35.
- **P.L:** patch level 70–80; position 1 (PRE) veya 128 (POST) — test edilmeden 1 kullan.
- **BPM:** 120 varsayılan; şarkıya özel tempoda değiştir.

## Referans tarifler

- `tones/clean-jc120.json` — JC-120 clean, Rose Comp, Room, Jazz 212.
- `tones/crunch-plexi.json` — Plexi 100 + TS, Green 412, analog delay + room.
- `tones/metal-80s.json` — JCM800 + TS, V30 412, hafif room.
- `tones/lead-slo.json` — SLO 100 + TS, SLO 412, tape echo + plate.
- `tones/metal-modern.json` — Diezel VH4 + TS, Rect 412, sıkı gate.

Yeni ton: `tones/*.json` kopyala, model/knob değiştir, `PROMPT.md` kurallarına uy.
