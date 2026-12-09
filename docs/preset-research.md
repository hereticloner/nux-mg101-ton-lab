# MG-101 Preset Araştırması — Kaynaklar, Dönüşüm ve Seed Kütüphanesi

> Tarih: 2026-12-09 · Yöntem: Tonelify sayfaları + rea (araştırmacı alt-ajan) raporu, ana ajan çapraz doğrulaması.
> Kural: Tonelify'ın anti-hallüsinasyon politikası benimsenir — elle doğrulanmamış URL kütüphaneye "kaynak" diye yazılmaz; tek-kaynak/çelişkili kayıtlar öyle işaretlenir. Ücretli pack içerikleri kopyalanmaz; spec'ler kendi knob değerlerimizle yazılır.

## Kaynak siteler

| Kaynak | Ne veriyor | Link |
|---|---|---|
| Tonelify MG-101 sayfası | 5 arketip başlangıç ayarı (saat yönü), amfi/kabin/efekt listeleri, fabrika patch listesi | https://tonelify.com/gear/nux-mg-101 |
| Tonelify Tone Match | Akış + yöntem (belgeli rig → senin ekipmanına çeviri) | https://tonelify.com/tone-match |
| Tonelify About/metod | 4 taşıyıcı çeviri kuralı, kaynak politikası, katalog kapsama | https://tonelify.com/about |
| Tonelify llms.txt | 277 şarkı / 249 ekipman özeti, makine-okunur indeks | https://tonelify.com/llms.txt |
| ToneAdapt MG-101 | Şarkı bazlı knob değerleri (0–10) | https://www.toneadapt.com/amps/nux-mg-101 |
| ChopTones MG-101 pack'leri | Ücretli (€19,90) — yalnız katalog/şarkı referansı, içerik kopyalanmaz | https://www.choptones.com/products/essentials-nux-mg-101 |
| Jimmy Lin JL-British Pack | Ücretsiz patch videosu | https://www.youtube.com/watch?v=Gp5yME3YOeY |

## Dönüşüm: saat yönü → 0–100

Düğme yayını 7:00→5:00 kabulüyle 12:00=50: 9:00≈25, 11:00≈42, 12:00=50, 1:00≈58, 2:00≈67. ToneAdapt 0–10 değerleri ×10.

## MG-101 arketip başlangıç ayarları (Tonelify, saat yönü)

- **Clean:** Twin Rvb Gain 9:00, Bass 12:00, Mid 12:00, Treble 1:00 + CE-1 mod, TWIN 212 kabin
- **Blues/edge:** Brit Blues Gain 12:00, Bass 11:00, Mid 1:00, Treble 12:00 + T Screamer (drive düşük, level yüksek)
- **Classic rock:** PLEXI 100 Gain 2:00, Bass 12:00, Mid 1:00, Treble 1:00 + GREEN 412/G12M 412
- **Metal:** VBER HIGAIN Gain 2:00, Bass 1:00, Mid 11:00, Treble 1:00 + NG açık, T Screamer boost; alternatif DUAL RECT + RECT 412
- **Lead:** SLO 100 Gain 2:00, Bass 12:00, Mid 1:00, Treble 12:00 + Digi Delay (düşük level) + Hall reverb

## Seed şarkı kütüphanesi (12)

Her satır: orijinal kurulum **Tonelify sayfasından** (tek kaynak işaretli; alt kaynaklar sayfada listeli, ayrıca çekilmedi). MG-101 amfi eşlemesi gain-aralığı mantığıyla öneri (yorum). İhtilaflı/belgesiz amfi kesin bilgi gibi yazılmaz.

| Şarkı | Orijinal kurulum (özet) | MG-101 amfi önerisi | Kaynak |
|---|---|---|---|
| Master of Puppets | Jackson King V → Mesa Mark IIC+ preamp → Marshall head/4x12; NG→dist→kısa room reverb | VBER HIGAIN / DUAL RECT | https://tonelify.com/explore/master-of-puppets |
| Enter Sandman | ESP MX Explorer (EMG) → Mesa Mark IIC++ + Jose-mod Marshall blend; intro wah+chorus | DUAL RECT | https://tonelify.com/explore/enter-sandman |
| Seek & Destroy | Electra Flying V kopyası → modifiye 70'ler Marshall Super Lead; NG→dist→room | BRIT 800 / 1987 X 50W | https://tonelify.com/explore/seek-and-destroy |
| Floods | Washburn Dime → Randall RG-100 SS; final squeal'da DigiTech Whammy; 2 lead take üst üste | VBER HIGAIN / DIE VH4 | https://tonelify.com/explore/floods |
| Slow Dancing in a Burning Room | Strat → Two-Rock/Dumble/Marshall/Fender karışımı (parçaya özgü belgelenmemiş); light OD + spring reverb | Brit Blues (edge) | https://tonelify.com/explore/slow-dancing |
| Hotel California | Felder '59 Les Paul → cranked dar-panel Tweed Deluxe (pedalsız); parçalar arası hesap çelişkisi var | Tweedy | https://tonelify.com/explore/hotel-california |
| Sweet Child O' Mine | Derrig LP replika → S.I.R. kirası ekstra gain katmanlı 100W Marshall (kimliği ihtilaflı); Eb akort | BRIT 800 | https://tonelify.com/explore/sweet-child-o-mine |
| Back in Black | Angus SG → Schaffer-Vega wireless → 100W Marshall Super Lead; Malcolm Gretsch Jet → '71 Marshall Super Bass | PLEXI 100 | https://tonelify.com/explore/back-in-black |
| Walk | Washburn + Bill Lawrence L-500XL → Randall Century 200 SS; Furman PQ-4 → MXR 6-band → Rocktron Hush; scooped | VBER HIGAIN | https://tonelify.com/explore/walk |
| Holy Wars | Jackson King V/Kelly; **amfi belgelenmemiş** (Tonelify açıkça yazar) | BRIT 800 (yorum) | https://tonelify.com/explore/holy-wars-the-punishment-due |
| Crazy Train | '74 LP Custom → MXR Distortion+ → MXR 10-band EQ (mid boost) → Marshall 1959 Super Lead, hafif OD | PLEXI 100 + EFX drive | https://tonelify.com/explore/crazy-train |
| Stairway to Heaven | '59 Telecaster → küçük amfi (Supro mu Marshall mı ihtilaflı), cranked → spring reverb | Tweedy | https://tonelify.com/explore/stairway-to-heaven |

## Tonelify çalışma mantığı (analiz özeti)

1. **Ses işlenmiyor (matcher'da):** belgeli rig metni + senin ekipmanın → çeviri. Tone Check tek sesli parça: tarayıcıda yerel 8 sn, 5 bant denge okuması, yükleme yok.
2. **Veri katmanları:** 277 şarkı kaydı (orijinal rig "reported", generic 5-knob başlangıç noktası, zincir, pickup, kaynaklar) + 249 ekipman (113'ünde doğrulanmış kontrol listesi; olmayan knob'a ayar yok).
3. **Çeviri kuralları:** gain yapısı + EQ eğrisi + pickup pozisyonu + efekt sırası taşınır; knob rakamı taşınmaz. Pickup telafisi: humbucker sıcak/karanlık → düşük gain, daha treble; single-coil tersi.
4. **Kaynak politikası:** URL ancak elle doğrulanırsa linklenir; çelişkiler "reported not confirmed" diye yazılır.
5. **Ücret:** matcher planlı (Stage $6,99/ay 20 match; Headliner $10,99 sınırsız; ilk 7 gün ücretsiz), kütüphane sayfaları ücretsiz.
