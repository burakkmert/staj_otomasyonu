# Uydurma test formları

Bütün kişi, firma, telefon, IBAN ve kimlik bilgileri uydurmadır. Gerçek EK-1, EK-1A ve EK-2 şablonları
kullanıldı. Her hatalı formda tek hata vardır; böylece neyin kaçtığı görülür.

| Form | Ne denenecek | Beklenen |
|---|---|---|
| **Hatasız (3)** | | |
| EK-1_01 | Hatasız, ücretsiz | Hata yok |
| EK-1_02 ve EK-2_02 | Hatasız, ücretli, cumartesi çalışılıyor | Hata yok |
| EK-1A_10 | Hatasız, dönem içi; haftada üç gün | Hata yok (yalnızca okuma ölçülür) |
| **Boş kalması normal (3)** | | |
| EK-1_03 | Faks boş | Mesaj gitmez |
| EK-1_11 | İlk staj, önceki staj kutusu boş | Mesaj gitmez |
| EK-1_12 ve EK-2_12 | Katkı kutusu, banka ve IBAN boş | Mesaj gitmez, hocaya işaretli gider |
| **Alan hatası (5)** | | |
| EK-1_04 | Doğum tarihi boş | 4 numaralı kontrol |
| EK-1_13 | TC'nin son hanesi yanlış | EK-3'te sarı alan (öğrenci yanlış numarayı kendi yazarsa 5) |
| EK-1_14 | Ücret sorusu boş | 4 ve 26 numaralı kontroller |
| EK-1_15 | Mühendis sayısı 0 | 11 numaralı kontrol |
| EK-1_16 ve EK-2_16 | IBAN'ın son hanesi yanlış | EK-3'te sarı alan (öğrenci yanlış numarayı kendi yazarsa 32) |
| **Tarih hatası (4)** | | |
| EK-1_05 | Bitiş 30 Temmuz yazılmış | 17 numaralı kontrol, doğrusu 2 Ağustos |
| EK-1_17 | Formda 28 Haziran, başvuruda 5 Temmuz | 14 numaralı kontrol |
| EK-1_18 | 6 Temmuz Salı, sebep yazılmış | 15 numaralı kontrol (komisyona işaretli düşer) |
| EK-1A_19 | Haftada iki gün işaretli | 21 numaralı kontrol (şimdilik yalnızca okuma denemesinde) |
| **İmza (2)** | | |
| EK-1_06 | İmza var, kaşe yok | 24 numaralı kontrol |
| EK-1_20 | Öğrenci imzası yok | 25 numaralı kontrol |
| **Belge (3)** | | |
| EK-1_07 | Ücret Evet, EK-2 yok | 27 numaralı kontrol |
| EK-1_08 | Bulanık fotoğraf | 3 numaralı kontrol, "emin değilim" demeli |
| EK-1_21 | Eski sürüm (Rev. 00), revizyon tarihi elle yazılmış | 1 numaralı kontrol |
| **Ölçüte girmez** | | |
| EK-1_09 | 03 ile aynı görünüm; sahte okuyucu doğum tarihinden emin olmaz | EK-3'te sarı alan |

`beklenen.json`: her formda gerçekte yazan bilgiler. Formlar bu dosyadan üretilir, okuma sonucu da bununla
karşılaştırılır. Bir değeri değiştirmek için önce `beklenen.json`'u değiştir, sonra formları yeniden üret:

    docker compose -f docker-compose.araclar.yml run --rm --build form-uretici

Okuma servisine belge gönderilirken bu dosya, `beklenen.json` ve dosya adı gönderilmez; adlar cevabı ele verir.

## Sistemde doldurulup indirilen formlar (`sistemden/`)

Başvuru akışında öğrenci formu sistemde doldurur, sistem resmi şablonu doldurup PDF indirtir; öğrenci
imzalatıp kaşeletip taratarak yükler. Bu klasördeki formlar böyle indirilmiş, sonra imzalanıp taranmış
sayılır. Kaynakları `beklenen.json` içindeki `sistemden` kayıtlarıdır: `girilen`, formdaki bütün bilgiler
(öğrencinin yazdıkları, hesaptan ve staj günlerinden gelenler). Formda basılı yazanlar uygulamanın kendi
kodu ile bundan çıkarılır; sahte okuyucu da aynı yolu kullanır.

| Dosya | Durum |
|---|---|
| EK-1_31_imzali_kaseli.pdf | İmzalı, kaşeli; girilen bilgilerle tutar. Başvuru gönderilebilir. |
| EK-1_32_ucretli_imzali.pdf, EK-2_32_ucretli_imzali.pdf | Ücretli staj; ikisi de tutar. |
| EK-1_33_elle_degistirilmis.pdf | İşyeri telefonunun üstü çizilip elle yeniden yazılmış; komisyona işaretli düşer (madde 57). |
| EK-1_34_baska_basvurunun_formu.pdf | Başka başvurunun formu (PDF'te görünmez kimlik); yüklenmez. |
| EK-1_35_imzasiz.pdf | İmza ve kaşe yok. |
| EK-1_36_eski_bilgiler.pdf | Faaliyet alanı eski bilgiyle basılı; güncel form değil (madde 58). |

Yeniden üretmek (internete çıkmadan, uygulamanın şablon kodu ile):

```powershell
docker compose -f docker-compose.araclar.yml run --rm --build sistemden-uretici
```

`demo/` klasörü deneme modunun (`python -m app.demo_verisi`) belgeleridir; beklenen değerleri
`demo/beklenen.json` ve `demo/staj_sonu/beklenen.json` içindedir. Yeniden üretmek:

```powershell
docker compose -f docker-compose.araclar.yml run --rm sistemden-uretici --klasor demo
```

```powershell
docker compose -f docker-compose.araclar.yml run --rm --entrypoint python form-uretici staj_sonu.py --demo
```

Eski (elle doldurulmuş) örnekler de yeni akışta kullanılır: öğrenci aynı bilgileri sistemde yazıp formu
indirir, taranmış örnek girilen bilgilerle karşılaştırılır.
