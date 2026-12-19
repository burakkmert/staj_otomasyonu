"""Bildirim: öğrenciye giden mesajlar (güncel_ayarlar 10. bölüm, yol_haritası M4).

- saglayici/: mesajı gönderen tek yer. E-posta (SMTP ya da sahte) ve Telegram (Bot API ya da sahte).
  Hangisinin kullanılacağı .env'den seçilir; okuma ve sohbet modüllerindeki düzenle aynı.
- metinler.py: bütün mesaj metinleri. TC, IBAN, telefon ve belgeden okunan değerler yazılmaz.
- eksikler.py: eksik listesi (öğrencinin ekranda gördüğü sorun yazısı ya da değersiz karşılığı).
- gonderim.py: mesaj önce bildirimler tablosuna "bekliyor" diye yazılır, sonra gönderilir. Tekil
  anahtar aynı mesajın iki kez gitmesini engeller; gönderilemeyen mesaj sonraki turda yeniden denenir.
- kurallar.py: ne zaman hangi mesaj gider (eksikle çıkma, hatırlatmalar, karar, panel değişikliği).
- telegram_bagla.py: öğrencinin Telegram hesabını tek kullanımlık kodla bağlar, kaldırır.
- telegram_yoklama.py: bota gelen mesajları getUpdates ile alır. telegram_deneme.py: elle deneme komutu.
- zamanlayici.py: APScheduler; kuralları belli aralıkla çalıştırır. "Bugün" app.saat'ten okunur.
"""
