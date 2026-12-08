# MG-101 Ton Lab — Şarkıdan Ton Çıkarma (Dinleyen Analiz) Tasarımı

Tarih: 2026-12-08 · Karar: A1 (iki turlu üretim) + yt-dlp derin analiz + LLM dinlemesi, ardından B halkası · Durum: **onaylandı (2026-12-08)** — dinleme rotası: **Google Gemini API doğrudan** (`gemini-3.5-flash` varsayılan; bkz. ölçüm düzeltmesi)
Bu doküman, `2026-12-07-mg101-di-preview-design.md` içindeki önizleme kapsamını değiştirmez; şarkı→spec hattını yeniden tasarlar. Önizleme/cihaz kalibrasyonu B halkasında ölçümle kapanır.

## Neden

Kullanıcı şikâyeti üç katmanlı (2026-12-08 ölçümü):

1. **Şarkı→spec tahmini:** YouTube linki yalnız başlık+kanal getiriyor (`backend/youtube.py`, oEmbed). LLM'e tek cümle gidiyor ("tarza en yakın amfiyi seç", `backend/llm.py:68-76`); bilgi kaynağı ücretsiz modelin ezberi. Sistem promptu 7 genel kovaya indirgiyor, BPM hep 120 (`prompt/system_prompt.txt`).
2. **Spec→cihaz ölçeği:** değerlerin cihazda 0–100 olarak nasıl duyulduğu doğrulanmadı; LLM'in "gain 70"i cihaz karşılığını vermeyebilir.
3. **Spec→preview:** yaklaşık motor (25 amfi→7 capture; bkz. 7 Aralık tasarımı).

Render deterministiktir ve gerçek QuickTone export'uyla doğrulanmıştır (8402 B) — sorun render değil, girdidir. Bu turun hedefi **1. katman**: şarkının tonunu gerçekten çıkaran bir analiz hattı. 3. katman B halkasında ölçümle hizalanır.

## Ölçülen gerçekler (2026-12-08, canlı problar)

- **"LLM dinler" gerçek — rota Google doğrudan (ölçüm düzeltmesi, 2026-12-08):** İlk problardaki "cheaper/gemini-3.8-flash duyuyor, doğrudan Gemini bozuyor" sonuçları **geçersizdir** — araştırmacı hatası: DI dosyaları 24-bit WAV iken 16-bit okunmuş, modellere gürültü gitmiş. Doğru çözme (24-bit decode) + filtreli 16 kHz downsampling + RMS normalizasyonu (-18 dB) ile `gemini-3.5-flash` (Google API doğrudan) temiz/thrash kliplerini doğru ayırt etti (temiz: caz tonu/swing/distorsiyon yok; thrash: kirli/agresif riff/distorsiyon). Ders: ses çözümleme el yazısıyla yapılmaz; hatta ffmpeg decode zorunludur.
- **Duymayanlar:** `mimo-v2.6-flash/pro` (OpenCode Go doğrudan: `audio_tokens` 0–38, "ses yok" dedi), `muse-spark-1.3-contributor` (400 "not portable"), `cheaper/qwen3.8-omni-flash` (kontrolde elendi: temiz klibe de aşırı kirli dedi — uyduruyor).
- **Format/kapasite kırılganlığı:** `cheaper/gemini-2.5-flash` vb. 400'leri bozuk klip artefaktıyla karışık sonuçtur; kesin olanlar: doğrudan Google'da 503 kapasite dalgalanması (sık) ve 300 sn header timeout görüldü. Hat tek modele kilitlenmez; retry + fallback tanımlıdır.
- **Ekran görüntüsündeki Free modeller işimize yaramaz:** `s3-pro`/`s3-pro-free` (fish-audio) ve `gemini-3.8-flash-lite-tts` TTS'dir — metni sese çevirir, ses dinlemez. Bizim yönümüz tersi: ses girişi → metin analizi.
- **Maliyet belirsiz:** prob yanıtlarında ve `usage_history`'de ücret alanı yok. CheaperInference bakiyesi screenshot'ta **$0.10** görünüyor — uzun analizlerin maliyeti Faz 0'da ölçülüp tasarım kilitlenecek.
- **Altyapı:** nux-tone imajında ffmpeg/yt-dlp yok (eklenebilir; egress çalışıyor). Compose bellek limiti 512 MB → librosa gibi ağır DSP yok; numpy-hafif ölçüm + ses modeli başrolde.
- **OmniRoute kalıcı açık:** kullanıcı kararı ile `restart=unless-stopped` yapıldı (2026-12-08). Analiz hattı OmniRoute'a bağımlıdır; kapalıysa net hata gösterilir, sessiz düşüş olmaz.

## Amaçlar

- YouTube linkinden (veya yüklenen ses dosyasından) şarkının gitar tonunu **ölçerek ve dinleyerek** çıkarmak: enstrüman(lar), çalım karakteri, gain seviyesi, duyulan efektler (delay/reverb/mod), tempo, EQ karakteri.
- Çıktıyı mevcut katalog kısıtlarına uyan tek bir spec'e çevirmek (iki turlu: dinleme analizi JSON'u → spec).
- İşin yavaş olmasını kabul etmek: asenkron job, kullanıcı beklemeden ilerlemeyi görür.
- B halkasıyla devam: üretilen tonun şarkıyla ve cihazla farkı ölçülür, düzeltme önerilir.

## Amaç dışı

- MG-101'in birebir DSP modellenmesi, canlı gitar girişi, cihaza yazma (mevcut hard rule'lar aynen).
- Tam miksten gitarı ayırma (stem separation): analiz karakter çıkarır, birebir ton çıkarmaz; bu sınır kullanıcıya açık söylenir.
- Sunucu tarafında ses render'ı (preview tarayıcıda kalır).

## Yaklaşımlar

1. **DSP-only analiz:** tempo/spektrum/dinamik ölçümü → LLM yorumu. Altyapısız ama "dinleme" hissi zayıf; bozulma/e-fekt tahmini kaba.
2. **Ses modeli ile dinleme (seçilen çekirdek):** yt-dlp ile segment indir → filtreli 16 kHz wav → `cheaper/gemini-3.8-flash` (OmniRoute) yapılandırılmış analiz JSON'u üretir → tur 2 spec. Ölçüldü, çalışıyor.
3. **DSP + ses modeli birlikte (uygulanan tasarım):** 2'nin üstüne numpy DSP özellikleri (tempo, RMS, bant enerjileri) ikinci sinyal olarak analize girer; çapraz kontrol ve fallback sağlar. Maliyet/veri artar ama sağlamlık artar — kullanıcının "yavaş ve sağlam" isteği bu.

## Hat tasarımı

```
YouTube URL / ses dosyası
  → [ses edinme] yt-dlp bestaudio (sunucu) veya kullanıcı yüklemesi; cache /data altında
  → [segment] intro + en gürültülü pencere (örn. 2×30–45 sn); 16 kHz mono, ortalama-havuz filtreli
  → [DSP] numpy: tempo, RMS/dinamik, bant enerjileri, parlaklık (ikincil sinyal)
  → [dinleme turu] Google Gemini API `gemini-3.5-flash` (doğrudan; anahtar nux-tone `.env`) → analiz JSON:
      enstrümanlar, çalım (temiz/kirli/lead), gain karakteri, efektler, tempo, EQ karakteri, güven
  → [spec turu] mevcut OpenCode Go yolu: analiz + katalog → spec (validate + 1 retry korunur)
  → [B1 oto halka] preview offline render vs şarkı segmenti: spektrum/RMS farkı → sınırlı tur
      otomatik rötuş önerisi (kullanıcı onayı/döngü sınırı ile)
  → [B2 cihaz halkası] standart DI + kayıt yönergesi → kullanıcı cihaz kaydı yükler →
      preview render ile fark ölçülür, kalibrasyon tabloları güncellenir
```

- **Job modeli:** uzun işler asenkron (`POST /api/analyze` → job id; `GET /api/jobs/{id}` durum). Job durumu `/data` altında; konteyner restart'ında kaybolan yarım iş net hata verir.
- **Güven kapısı:** dinleme analizi düşük güven verirse veya 400/503 dönerse akış mevcut başlık+tarif yoluna düşer ve kullanıcıya açıkça söylenir (sessiz stereotip yasak).
- **Maliyet kapısı:** her analiz öncesi tahmini süre/maliyet gösterilir; bakiye düşükse uyarı. Faz 0'da gerçek maliyet ölçülür.

## Fazlar ve kapılar

- **Faz 0 (spike, yarım gün):** gerçek bir şarkı segmentiyle (30–45 sn) `cheaper/gemini-3.8-flash` analiz kalitesi + maliyet + süre ölçümü. Kapı: karakter doğru mu (temiz/kirli, tempo, efektler)?
- **Faz 1:** yt-dlp+ffmpeg imaja, segment+DSP, dinleme turu, iki turlu spec, async job + asgari UI durumu. Kapı: kullanıcı kulağıyla 3 şarkıda (clean/lead/metal) spec kalitesi.
- **Faz 2 (B1):** offline render karşılaştırması ve sınırlı otomatik rötuş döngüsü.
- **Faz 3 (B2):** cihaz kaydı halkası ve kalibrasyon tabloları (preview capture/EQ/gain eşlemesi).

## Riskler

- CheaperInference fiyat/bakiye: bakiye $0.10 görünüyor; analiz maliyeti Faz 0'da ölçülmeden Faz 1'e geçilmez.
- Model/format kırılganlığı: aday model başına 400/503 değişiyor; hat tek modele kilitlenmez, aday listesi + fallback tanımlıdır.
- yt-dlp: YouTube bot kontrolüne takılabilir; dosya yükleme alternatifi her zaman durur.
- Halüsinasyon: ses modeli gürültü/efekt uydurabilir (clean probundaki "beyaz gürültü" notu gibi) — DSP çapraz kontrolü ve güven alanı bunu sınırlamak için var.
- Tam miks sınırı: vokal/davul karışımı analizi kirletir; segment seçimi bunu azaltır, kaldırmaz.

## Açık kararlar (tasarım onayında netleşecek)

- B halkasının şekli: (i) şarkıya karşılaştırma, (ii) cihaz kaydı, (iii) ikisi sıralı — önerim (iii), Faz 2/3 sırasıyla.
- Segment uzunluğu/maliyet dengesi (Faz 0 ölçümü belirleyecek).
- Analiz çıktısının kullanıcıya gösterimi (dinleme özeti paneli) — Faz 1 UI kapsamı.
