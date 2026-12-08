# Spike Raporu — Şarkı Dinleme (Faz 0, 2026-12-08)

Amaç: Gerçek şarkı segmentinin `gemini-3.5-flash` (Google API doğrudan) ile karakter analizi kalitesi + maliyet/süre ölçümü. Tasarım: `docs/superpowers/specs/2026-12-08-mg101-song-tone-extraction-design.md`.

## Yöntem

- Ses edinme: yt-dlp (Python paketi, sunucu dışı ölçüm ortamı) ile bölüm indirme + wav çıkarma.
  - Eagles — Hotel California (Official Audio), `dLl4PZtxia8`, 5–50. sn (temiz arpej girişi).
  - Metallica — Enter Sandman (Official Music Video), `CD-E-LDc384`, 27–72. sn (distorsiyonlu rif girişi).
- Hazırlık: ffmpeg ile 16 kHz mono, RMS -18 dB normalize (Hotel orijinal RMS -29,3 dB → +11,3 dB; Sandman -12,8 dB → -5,2 dB).
- Çağrı: Google `generateContent`, `inline_data` audio/wav, metin talimatı yalnızca duyulanı tarif etsin (temiz/kirli ayrımı açıkça istendi).
- Anahtar: OmniRoute DB kaydından konteyner içinde çözüldü; hiçbir çıktıya basılmadı.

## Sonuçlar

| Segment | Süre (çağrı) | Audio token | Model tarifi (özet) | Doğru mu? |
|---|---:|---:|---|---|
| Hotel California girişi | 19,1 sn | 1125 | Akustik gitar, temiz arpej/akor, yavaş-orta tempo, distorsiyon yok | Evet (giriş temiz arpej) |
| Enter Sandman rif | 57,1 sn | 1125 | Elektro gitar + davul + bas, kirli distorsiyonlu, orta tempo rock | Evet |

- Toplam token/çağrı: ~1600–1750 (prompt 1197 + çıktı). Anahtar AI Studio ücretsiz kotasında; ücret alanı yanıtta yok.
- Süre değişken: 19–57 sn (45 sn ses için). Asenkron job tasarımı bu yüzden zorunlu; kullanıcı beklemesi olağan.

## Kritik dersler

1. **24-bit decode tuzağı:** NAM demo DI dosyaları 24-bit WAV; 16-bit sanıp okumak saf gürültü üretir ve tüm model yargılarını bozar. Hattaki tek decode yolu ffmpeg olmak zorunda (bkz. tasarım düzeltmesi).
2. **Seviye normalizasyonu şart:** DI kayıtları -28 dB RMS civarında sessiz; normalize edilmeyen ses modelde zayıf/zor algılanır.
3. **Kapasite dalgalanması:** aynı gün 503 birden çok kez görüldü; tek retry + fallback tasarımda sabit.
4. Segment seçimi analizi belirler: Sandman'in 27. sn'si hâlâ temiz arpejdir; distorsiyonlu bölüm ~30. sn'de girer ve model doğru bölümü yakaladı.

## Kapı kararı

**GEÇTİ.** İki şarkıda da karakter sınıfı (temiz/kirli, enstrümanlar, tempo hissi) doğru. Faz 1 (audio_prep + jobs + google_listen + iki turlu üretim) bu planla ilerleyebilir. Kulak kapısı (kullanıcının kendi 3 şarkısıyla spec kalitesi) Task 8'de.
