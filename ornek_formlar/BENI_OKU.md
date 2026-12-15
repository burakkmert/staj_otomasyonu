# Uydurma test formları

Bütün kişi, firma, telefon, IBAN ve kimlik bilgileri uydurmadır. Gerçek EK-1 ve EK-2 şablonları kullanıldı.

| Dosya | Ne denenecek | Beklenen |
|---|---|---|
| EK-1_01 | Hatasız, ücretsiz | Hata yok |
| EK-1_02 ve EK-2_02 | Hatasız, ücretli, cumartesi çalışılıyor | Hata yok |
| EK-1_03 | Faks boş | Hata yok, mesaj gitmez |
| EK-1_04 | Doğum tarihi boş | 4 numaralı kontrol |
| EK-1_05 | Bitiş 30 Temmuz yazılmış | 17 numaralı kontrol, doğrusu 2 Ağustos |
| EK-1_06 | İmza var, kaşe yok | 24 numaralı kontrol |
| EK-1_07 | Ücret Evet, EK-2 yok | 27 numaralı kontrol |
| EK-1_08 | Bulanık fotoğraf | 3 numaralı kontrol, "emin değilim" demeli |

`beklenen.json`: her formda gerçekte yazan bilgiler. Okuma sonucu bununla karşılaştırılır.
Claude'a belge gönderilirken bu dosya, `beklenen.json` ve dosya adı gönderilmez; adlar cevabı ele verir.
