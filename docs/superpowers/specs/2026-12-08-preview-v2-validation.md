# MG-101 Preview v2 — Doğrulama Durumu

Tarih: 2026-12-08 · Durum: **otomatik kapılar yeşil, kullanıcı kulak kapısı bekliyor**

## Otomatik olarak kanıtlananlar

- Backend: 74 test geçti (3 mevcut FastAPI deprecation warning'i ile).
- Frontend: 74 test geçti ve production build başarılı.
- Canonical sözleşme: aynı tone+katalog için `preview-v1` zinciri, varlık ID/URL/hash ve uyarılar tek backend üreticisinden gelir.
- Varlık paritesi: registry aynı demo capture/IR kimliğini, yolunu ve SHA-256 değerini tarayıcı spec'i ile sunucu render'ına verir; eksik varlık fail-closed'dur.
- Cache: anahtar artık ham tone yerine canonical PreviewSpec'i ve asset hash'lerini içerir.
- Stage raporu: render sonucu `di`, `nam_input`, `nam_output`, `master` RMS/peak değerlerini, spec sürümünü ve asset hash'lerini taşır.
- Convolution seviyesi: Pedalboard/JUCE dosya IR normalizasyonunun neden olduğu kayıp, regresyon testiyle geri alınıyor; aynı düzeltme kabin ve reverb yollarında uygulanıyor.
- CLI: `scripts/compare_preview_audio.py` iki WAV için seviye, hizalı null gecikmesi/korelasyonu, hizalı spektrum MAE ve ilk varışı JSON olarak raporlar.
- Gerçek yerel smoke: 3 sn crunch DI ile metal fallback tonu (BRIT 800 + V30 412) Node NAM çıkarımından geçti; süre 3,0 sn, peak −4,4 dB, RMS −9,3 dB, `cab_baked: false`, `reverb_mode: convolution`. Stage RMS/peak: DI −29,3/−8,4 dB; NAM input −11,1/+5,9 dB; NAM output −21,1/−9,2 dB; master −9,3/−4,4 dB. NAM-in peak'i iç float sinyalde 0 dBFS üstündedir; capture sürüş seviyesi kulak/referans ile ayrıca doğrulanmalıdır. CLI self-null lag 0, korelasyon 1,0, spektrum MAE 0 ölçüldü.

## Henüz kanıtlanmayanlar

- Tarayıcı canlı zinciri ile sunucu render'ı arasındaki gerçek NAM null/spektrum farkı. Otomatik testler sentetik/stubbed NAM kullanır; browser offline export hattı yoktur.
- Kullanıcının kulak kararı. Bu olmadan v2 “daha doğru duyuluyor” sayılmaz.
- Tone3000 lisanslı server capture'larının canonical v2'de tarayıcıya servis edilmesi. Lisans doğrulanana kadar v2 aynı bundled demo capture/IR kümesini kullanır; legacy override resolver'ı korunur.
- Eminence IR'daki 37 ms'nin ne kadarının dijital sessizlik olduğu. Orijinal varlık değiştirilmedi.
- SQLite yedeği ve template/CT-BOGNA IR yükleme akışı bu fazda değiştirilmedi.

## Kullanıcı kulak testi protokolü

Uygulamayı HTTPS adresinden açın: `https://<tailnet-host>:8443`.

Her çift için aynı tone ve aynı DI'yi kullanın:

1. JAZZ CLEAN / clean DI (temiz)
2. BRIT 800 / crunch DI (orta gain)
3. DUAL RECT veya DIE VH4 / metal DI (yüksek gain)

Her ton için:

1. Tarayıcıda zinciri başlatın, 10 saniye dinleyin.
2. **Sunucuda render et ve dinle** ile aynı tonu render edin.
3. İki kaynağı aynı bölüme sarıp seviyelerini ±0,2 dB içinde eşitleyin; önce sadece robotik/metalik artefakt, seviye sıçraması ve çift kabin var mı bakın.
4. Mümkünse 12 denemelik ABX yapın: her denemede X'in A mı B mi olduğunu not edin.
5. Her çift için 1–5 benzerlik puanı verin; 5 = ayırt edilemez.

Bana şu çıktıyı göndermeniz yeterli:

```text
Ton/DI:
Tarayıcı puanı:
Sunucu puanı:
ABX: x/12
Robotik/metalik artefakt:
Seviye farkı:
Reverb kuyruğu:
Diğer not:
```

## Ölçüm komutu

İki WAV dosyanız varsa:

```bash
python3 scripts/compare_preview_audio.py referans.wav aday.wav
```

Çıktıdaki `lag_samples`, hizalı `residual_db`, `correlation`, `spectral_mae_db` ve ilk varış farkı birlikte yorumlanmalıdır. Tam zincirde sample-null başarısı şart değildir.

## Geri dönüş

Tarayıcıda `?preview=v1` eski yerel mapping yoluna döner. Sunucu tarafında değişiklikler additive'dir; eski varlıklar ve veritabanı şeması korunur.
