# MG-101 Ton Lab — Arayüz yeniden tasarımı: "Rack"

Tarih: 2026-12-08 · Durum: onaylandı (2026-12-08)

## Amaç ve neden

Kullanıcı mevcut arayüzü "AI slop" olarak nitelendiriyor. Sorun palet değil, kimlik:
ekran aynı anda pedal-board, SaaS landing page ve dergi gibi duruyor. Emoji ikonlar,
her yerde pill/chip, sahte donanım süsleri (master knob, ızgara, parlayan LED'ler),
üç farklı yazı tipi ve düşük bilgi yoğunluğu bu hissin başlıca kaynakları.

Hedef: uygulamanın ne olduğuna karar vermiş, tek kimlikli bir **pro-audio rack
editörü** gibi görünmesi. Süs değil, alet.

## Kapsam

- **Yalnız frontend:** `frontend/src/*` (App, BlockCard, Knob, styles) ve
  `frontend/index.html` (font bağlantısı).
- **Değişmeyenler:** backend, `renderer.py`, `catalog/`, `prompt/`, Dockerfile,
  docker-compose, API sözleşmesi, iş akışları (üret / düzenle / önizle /
  kütüphane / ayarlar / yardım).
- **Bu fazda özellik eklenmez.** Özellik listesi ayrı bir ikinci faz.

## Yaklaşımlar

1. **A. Pro-audio rack (seçildi):** koyu, sıkı, mono etiketli, tek vurgu, süs yok.
2. B. Gerçek pedalboard: fiziksel stompbox taklidi. Kitsch'e yakın, çok CSS, küçük
   ekranda okunaksız.
3. C. Sade editöryel: alet kimliğini tamamen bırakır. En az risk, en az karakter.

A seçildi: ton uygulamasına en dürüst kimlik ve en iyi taranabilirlik.

## Tasarım ilkeleri

1. Ekran bir enstrüman editörüdür, tanıtım sayfası değil.
2. Hiçbir süs işlevsiz olmaz: sahte knob, ızgara, glow kaldırılır.
3. Tek vurgu rengi ve yalnız **durum** için (aktif blok, odak, birincil eylem).
4. Bilgi yoğunluğu yüksek, boşluk disiplinli: büyük başlık yerine net hiyerarşi.
5. Sayısal değerler ve model adları her zaman mono.

## Tipografi

- **Kalkar:** Bebas Neue, Inter, JetBrains Mono.
- **Gelir:** IBM Plex Sans (400/500/600) arayüz metni; IBM Plex Mono (400/500)
  değerler, model adları, etiketler. Türkçe karakter desteği tam.
- Ölçek: 11 / 12 / 13 / 15 / 18 / 22. Görünüm başlıkları (h1) 22px, bölüm
  başlıkları (h2) 18px. 56px hero başlığı yok.
- Etiketler: 11px, mono, uppercase, harf aralığı 0.08em.

## Renk

| Rol | Değer |
| --- | --- |
| Zemin | `#0B0B0B` |
| Panel | `#111113` |
| Panel 2 | `#17171A` |
| Saç teli çizgi | `#26262A` |
| Metin | `#E7E4DE` |
| Soluk metin | `#8C877E` |
| Vurgu (amber) | `#D09030` |
| Başarı / hata | `#6FAF7A` / `#C24B3A` |

Glow yok; yalnız 1px çizgi ve hafif iç gölge. Vurgu dolgu olarak yalnız birincil
düğmede ve aktif durum göstergesinde.

## Yerleşim

- **Top bar (52px):** solda düz wordmark `MG-101` + mono `TON LAB`; sağda model
  adı, küçük bağlantı noktası ve durum metni. Gradyan yok.
- **Sidebar (200px):** emoji yerine ince çizgi SVG ikonlar; düz liste, aktif
  öğede 2px amber sol çizgi. Alt kısımda mono DURUM satırları.
- **Ana alan:** maks. 1280px, 24px boşluk.

## Editör yeniden yapısı (ana değişiklik)

Bugün 10 blok kartı ızgarada, her biri kendi model select'i ve tüm knob'larıyla;
ekran sıkışık ve odak dağınık.

Yeni yapı:

1. **Araç çubuğu:** ton adı, BPM, kaydet/indir/temizle kısa eylemleri.
2. **Sinyal rayı:** yatay blok şeridi `P.L → GATE → CMP → EFX → AMP → CAB → EQ →
   MOD → DLY → RVB`; her öğe ad + kısa model adı + on/off noktası. Tıklayınca
   seçilir.
3. **Parametre paneli:** seçili bloğun model select'i, bypass anahtarı ve
   knob'ları tek ferah panelde.

Böylece bilgi kaybolmaz, ekran nefes alır ve "rack" metaforu gerçekten kurulur.
`sr` bloğu rayın sonunda sabit seviye olarak kalır.

## Diğer görünümler

- **Üret:** küçük başlık, prompt alanı ana odak; örnekler pill değil, ince çerçeveli
  kısa düğmeler; YouTube satırı aynı işlevle düz.
- **Kütüphane:** düz kart/liste, mono meta, tek satır eylemler.
- **Ayarlar / Yardım:** düz paneller, mono uppercase bölüm başlıkları.

## Bileşenler

- **Knob:** SVG dial, ince yay, mono değer, etiket; mevcut range-input erişimi
  korunur (sürükleme, klavye, tekerlek).
- **Toggle:** 34×18 düz anahtar.
- **Düğmeler:** birincil (amber dolgu), ikincil (saç teli çizgi), hayalet.
- **Toast:** düz, sol kenarı renkli, sağ altta.

## Erişilebilirlik

- `:focus-visible` net halka; kontrast ≥ 4.5:1; mevcut aria etiketleri korunur.
- Ray öğeleri klavyeyle gezilebilir (`button`).

## Test ve doğrulama

- `npm test` (mevcut 56 test) yeşil kalmalı; mantık dosyalarına dokunulmaz.
- `npm run build` başarılı olmalı.
- Kırılımlar: 1200 / 900 / 560 korunur; ray mobilde yatay kaydırılır.
- Görsel doğrulama kullanıcıda: canlı ekranı açıp bakacak.

## Yapılmayacaklar

- Özellik ekleme (ikinci faz), backend değişikliği, yeni UI kütüphanesi, Tailwind.
- Test dosyalarını ve ses zinciri mantığını yeniden yazmak.

## Builder'a kalanlar

- Tam amber tonu ve panel kontrastı mockup'ta ince ayar.
- Ray + panel yüksekliği gerçek ekran görüntüsüne göre.
