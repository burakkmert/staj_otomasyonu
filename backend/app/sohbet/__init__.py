"""Chatbot (M6). Kaynak: docs/güncel_ayarlar.md (bazı bölümler hariç), açık duyurular ve
komisyon başkanının "kaynak olsun" dediği cevaplar.

- metin.py: Türkçe küçük harf, sözcükler, terimler, kapsama, beklenen değer karşılaştırması
- parcalar.py: kaynakları parçalara böler, kaynak_parcalari tablosunu günceller
- arama.py: PostgreSQL metin araması ve arama eşiği
- saglayici/: modele bağlanan kod (gemini, sahte); yerel modele geçerken yalnızca bu klasör değişir
- istem.py: modele giden talimat ve cevap şeması
- cevapla.py: bir sorunun yolculuğu; cevabın gösterilmesine kod karar verir
- sinir.py: girişsiz sorularda IP başına dakikalık sınır
- deneme.py: 15 soruluk setle gerçek model denemesi (kullanıcı çalıştırır)
"""
