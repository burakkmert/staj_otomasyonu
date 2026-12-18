"""Bildirim: öğrenciye giden mesajlar (güncel_ayarlar 10. bölüm, yol_haritası M4).

- saglayici/: mesajı gönderen tek yer. E-posta (SMTP ya da sahte) ve WhatsApp (şimdilik sahte).
  Hangisinin kullanılacağı .env'den seçilir; okuma ve sohbet modüllerindeki düzenle aynı.
- metinler.py: bütün mesaj metinleri. TC, IBAN, telefon ve belgeden okunan değerler yazılmaz.
- eksikler.py: eksik listesi (öğrencinin ekranda gördüğü sorun yazısı ya da maddenin adı).
- gonderim.py: mesaj önce bildirimler tablosuna "bekliyor" diye yazılır, sonra gönderilir. Tekil
  anahtar aynı mesajın iki kez gitmesini engeller; gönderilemeyen mesaj sonraki turda yeniden denenir.
- kurallar.py: ne zaman hangi mesaj gider (eksikle çıkma, hatırlatmalar, karar, panel değişikliği).
- zamanlayici.py: APScheduler; kuralları belli aralıkla çalıştırır. "Bugün" app.saat'ten okunur.
"""
