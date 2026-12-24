"""Veritabanı tabloları (2. aşama). Kalan tablolar ait oldukları aşamada eklenecek.

Tablolar ve ilişkileri:
- kullanicilar: herkesin hesabı; rol buradan gelir, e-posta alan adından değil.
- giris_kodlari: e-postaya giden kodların yalnızca özeti (hash). E-posta adresine bağlıdır,
  çünkü kayıtsız öğrencinin hesabı kod doğrulandıktan sonra açılır.
- donemler: yıl ve staj türüne göre başvuru dönemi.
- ayarlar: her dönemin kendi ayarları (dönem -> ayarlar). Bir dönemin ayarı değişince
  başka dönem etkilenmez.
- ayar_gecmisi: her değişikliğin eski ve yeni değeri, kim, ne zaman (ayar -> geçmiş).
- akademik_takvim, tatiller: bütünleme, ders dönemleri, resmi tatiller ve yarım günler.

Başvuru tabloları (3. aşama):
- basvurular: öğrencinin bir stajı (dönem, tür, kaçıncı staj, günler, durum).
- belgeler: yüklenen dosyalar. Eskisi silinmez; aynı türde son yüklenen geçerlidir.
- okumalar: bir belgenin okuma sonucu (modelin değerleri) ve öğrencinin düzeltmeleri.
- onaylar: EK-3 onay kutusunun ne zaman, hangi bilgilerle işaretlendiği; sıfırlanınca geçersiz olur.
- izinler: farklı başlangıç günü ve geç başvuru istekleri; hocanın cevabı.
- kontrol_maddeleri: her dönemin kontrol listesi, madde açık mı, sorun olunca ne olur.
- kontrol_sonuclari: her başvuruda her maddenin son sonucu.
- islem_kaydi: durum geçişleri, yüklemeler, belge açmalar, düzeltmeler: kim, ne, ne zaman, neden.

Portal ve chatbot (5. aşama):
- duyurular: başkanın panelden eklediği duyurular. Silinmez, kapatılır.
- sohbet_sorulari: soru-cevap bölümüne sorulan her soru, yapay zekânın ya da komisyonun cevabı ve kaynağı.
- kaynak_belgeler: komisyonun yüklediği yönetmelik, yönerge, el kitabı (soru-cevabın kaynağı).
- kaynak_parcalari: chatbot'un aradığı parçalar (güncel_ayarlar.md, açık duyurular, hocanın kaynak
  yaptığı cevaplar) ve arama sütunu (tsvector).

Bildirim (6. aşama):
- bildirimler: öğrenciye giden her mesaj (kanal, metin, durum, ne zaman). Tekil anahtar aynı
  mesajın iki kez gitmesini engeller. kullanicilar.son_islem ve basvurular.eksik_turu da bu aşamada.
- telegram_kodlari: Telegram hesabını bağlamak için üretilen tek kullanımlık kodların özeti.

Formların sistemde doldurulması (23 Aralık 2026, hoca_kararlari 12. bölüm):
- form_taslaklari: öğrencinin EK-1 (EK-1A) ve EK-2 için girdiği bilgiler; her kayıtta güncellenir.
- indirilen_formlar: öğrencinin indirdiği her form sürümü ve o sürümde kâğıda basılan bütün bilgiler.
  Yüklenen belge (belgeler.form_surumu) bu sürümlerden birine bağlanır ve onunla doğrulanır.
"""

from __future__ import annotations

import enum
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Index,
    UniqueConstraint,
    true as sa_true,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.sifreleme import SifreliDuzeltmeler, SifreliEk3Ozeti, SifreliFormDegerleri, SifreliOkumaVerisi
from app.veritabani import Taban


class Rol(str, enum.Enum):
    ogrenci = "ogrenci"
    baskan = "baskan"        # komisyon başkanı
    uye = "uye"              # komisyon üyesi (23 Aralık 2026): başkanla aynı yetki, panel hariç
    danisman = "danisman"
    buro = "buro"            # staj bürosu


# Komisyon: iki üye (başkan ve üye). Birinin kararı yeterli, ikisi de belge açar; panel yalnızca başkanda.
KOMISYON_ROLLERI = (Rol.baskan, Rol.uye)


class StajTuru(str, enum.Enum):
    yaz = "yaz"
    donem_ici = "donem_ici"


class TatilTuru(str, enum.Enum):
    tam = "tam"
    yarim = "yarim"


class Kullanici(Taban):
    __tablename__ = "kullanicilar"

    id: Mapped[int] = mapped_column(primary_key=True)
    eposta: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    # Kendiliğinden açılan öğrenci hesabında ilk girişte sorulur, o zamana kadar boştur.
    ad_soyad: Mapped[str | None] = mapped_column(String(200))
    rol: Mapped[Rol] = mapped_column(Enum(Rol, name="rol"))
    ogrenci_no: Mapped[str | None] = mapped_column(String(20))
    # Öğrencinin kişisel e-postası (okul adresine kod ulaşmayanlar için): numaraya ilk kez kişisel e-postayla
    # girilince bağlanır, sonra yalnızca bu adres kabul edilir. Başkan panelden sıfırlayabilir.
    kisisel_eposta: Mapped[str | None] = mapped_column(String(255), unique=True)
    # Okul e-postasına gelen kodla en az bir kez girildi mi? Değilse komisyon "Okul e-postası doğrulanmadı" görür.
    # Yalnızca kişisel e-postayla açılan hesap yanlış başlar; okul e-postasıyla girince doğru olur.
    okul_dogrulandi: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())
    telefon: Mapped[str | None] = mapped_column(String(20))
    # Bağlı Telegram sohbeti (bir sohbet tek kullanıcıya; öğrenci ya da komisyon üyesi). Bot engellenince boşalır ve koptu işaretlenir.
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    telegram_koptu: Mapped[bool] = mapped_column(Boolean, default=False)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Son istek zamanı: öğrenci eksikle çıktı mı (30 dakika işlem yok) buna bakılır (app.bildirim)
    son_islem: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def profil_eksik(self) -> bool:
        """Öğrencinin ilk girişte doldurması gereken bilgiler eksik mi?"""
        if self.rol != Rol.ogrenci:
            return False
        return not (self.ad_soyad and self.ogrenci_no and self.telefon)


class GirisKodu(Taban):
    __tablename__ = "giris_kodlari"

    id: Mapped[int] = mapped_column(primary_key=True)
    eposta: Mapped[str] = mapped_column(String(255), index=True)
    kod_ozeti: Mapped[str] = mapped_column(String(64))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    son_gecerlilik: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    yanlis_deneme: Mapped[int] = mapped_column(Integer, default=0)
    kullanildi: Mapped[bool] = mapped_column(Boolean, default=False)
    iptal: Mapped[bool] = mapped_column(Boolean, default=False)
    # Kişisel e-postayla girişte kodun istendiği öğrenci numarası (kod yalnızca o numaraya giriş açar)
    ogrenci_no: Mapped[str | None] = mapped_column(String(20))
    # "eposta": e-postayla gönderildi; "komut": sunucuda kod-uret komutuyla üretildi (e-posta gitmedi)
    kaynak: Mapped[str] = mapped_column(String(10), default="eposta", server_default="eposta")


class SistemAyari(Taban):
    """Döneme bağlı olmayan, panelden açılıp kapanan ayarlar (ör. kişisel e-postayla öğrenci girişi).
    Kayıt yoksa ayar açıktır; .env'de kapalıysa paneldeki değer ne olursa olsun kapalıdır."""

    __tablename__ = "sistem_ayarlari"

    ad: Mapped[str] = mapped_column(String(50), primary_key=True)
    acik: Mapped[bool] = mapped_column(Boolean)
    degistiren_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Donem(Taban):
    __tablename__ = "donemler"
    __table_args__ = (UniqueConstraint("yil", "staj_turu"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    yil: Mapped[int] = mapped_column(Integer)
    staj_turu: Mapped[StajTuru] = mapped_column(Enum(StajTuru, name="staj_turu"))
    acilis: Mapped[date | None] = mapped_column(Date)
    kapanis: Mapped[date | None] = mapped_column(Date)

    ayarlar: Mapped[list[Ayar]] = relationship(back_populates="donem")


class Ayar(Taban):
    __tablename__ = "ayarlar"
    __table_args__ = (UniqueConstraint("donem_id", "ad"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    donem_id: Mapped[int] = mapped_column(ForeignKey("donemler.id", ondelete="CASCADE"), index=True)
    ad: Mapped[str] = mapped_column(String(100))
    deger: Mapped[Any] = mapped_column(JSON, nullable=True)
    acik: Mapped[bool] = mapped_column(Boolean, default=True)

    donem: Mapped[Donem] = relationship(back_populates="ayarlar")


class AyarGecmisi(Taban):
    __tablename__ = "ayar_gecmisi"

    id: Mapped[int] = mapped_column(primary_key=True)
    ayar_id: Mapped[int] = mapped_column(ForeignKey("ayarlar.id", ondelete="CASCADE"), index=True)
    eski_deger: Mapped[Any] = mapped_column(JSON, nullable=True)
    yeni_deger: Mapped[Any] = mapped_column(JSON, nullable=True)
    eski_acik: Mapped[bool] = mapped_column(Boolean)
    yeni_acik: Mapped[bool] = mapped_column(Boolean)
    degistiren_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PanelGecmisi(Taban):
    """Yönetim panelindeki her değişiklik: kim, ne zaman, neyi değiştirdi; geri alınabilir.

    tur: ayar, madde, madde_ekle, donem, takvim. anahtar: ayarın adı, madde no, "acilis"/"kapanis"
    ya da takvim olayı."""

    __tablename__ = "panel_gecmisi"

    id: Mapped[int] = mapped_column(primary_key=True)
    donem_id: Mapped[int] = mapped_column(ForeignKey("donemler.id", ondelete="CASCADE"), index=True)
    tur: Mapped[str] = mapped_column(String(20))
    anahtar: Mapped[str] = mapped_column(String(100))
    eski: Mapped[Any] = mapped_column(JSON, nullable=True)
    yeni: Mapped[Any] = mapped_column(JSON, nullable=True)
    etkilenen: Mapped[int] = mapped_column(Integer, default=0)      # durumu değişen başvuru sayısı
    geri_alinan_id: Mapped[int | None] = mapped_column(ForeignKey("panel_gecmisi.id"))
    degistiren_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AkademikTakvim(Taban):
    __tablename__ = "akademik_takvim"
    __table_args__ = (UniqueConstraint("akademik_yil", "olay"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    akademik_yil: Mapped[str] = mapped_column(String(9))     # ör. "2026-2027"
    olay: Mapped[str] = mapped_column(String(50))             # ör. "bahar_butunlemesi"
    baslangic: Mapped[date] = mapped_column(Date)
    bitis: Mapped[date] = mapped_column(Date)


class Tatil(Taban):
    __tablename__ = "tatiller"

    id: Mapped[int] = mapped_column(primary_key=True)
    tarih: Mapped[date] = mapped_column(Date, unique=True)
    tur: Mapped[TatilTuru] = mapped_column(Enum(TatilTuru, name="tatil_turu"))
    ad: Mapped[str] = mapped_column(String(100))


# --- Başvuru (3. aşama) ---------------------------------------------------------


class BasvuruDurumu(str, enum.Enum):
    """yol_haritası 7. bölüm."""

    taslak = "taslak"                          # belgeler yükleniyor
    eksik_var = "eksik_var"                    # alan, belge ya da tarih hatalı
    onay_bekliyor = "onay_bekliyor"            # EK-3 ekranında, kutu işaretlenmedi
    komisyonda = "komisyonda"                  # gönderildi
    duzeltme_istendi = "duzeltme_istendi"
    onaylandi = "onaylandi"
    buroda = "buroda"
    stajda = "stajda"
    belgeler_bekleniyor = "belgeler_bekleniyor"
    degerlendirmede = "degerlendirmede"
    tamamlandi = "tamamlandi"
    reddedildi = "reddedildi"
    iptal = "iptal"


# Öğrencinin belge yükleyip bilgi düzeltebildiği durumlar
OGRENCIDE_DURUMLAR = {
    BasvuruDurumu.taslak, BasvuruDurumu.eksik_var, BasvuruDurumu.onay_bekliyor,
    BasvuruDurumu.duzeltme_istendi,
}


class OkumaDurumu(str, enum.Enum):
    sirada = "sirada"                  # yüklendi, okunmayı bekliyor
    okunuyor = "okunuyor"
    okundu = "okundu"
    okuma_bekliyor = "okuma_bekliyor"  # servis hatası; belge saklandı, sonra yeniden denenir
    hata = "hata"                      # servis dışı bir okuma hatası


class Basvuru(Taban):
    __tablename__ = "basvurular"

    id: Mapped[int] = mapped_column(primary_key=True)
    donem_id: Mapped[int] = mapped_column(ForeignKey("donemler.id"), index=True)
    ogrenci_id: Mapped[int] = mapped_column(ForeignKey("kullanicilar.id"), index=True)
    staj_turu: Mapped[str] = mapped_column(String(20))
    kacinci_staj: Mapped[int] = mapped_column(Integer)
    baslangic: Mapped[date] = mapped_column(Date)
    bitis: Mapped[date] = mapped_column(Date)            # tarih.py hesaplar
    cumartesi: Mapped[bool] = mapped_column(Boolean, default=False)
    durum: Mapped[str] = mapped_column(String(30), default=BasvuruDurumu.taslak.value)
    gonderim_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Başvuru öğrenciye her geri döndüğünde (komisyondan "Eksik var"a ya da "Düzeltme istendi"ye)
    # bir artar. Eksik mesajı ve hatırlatma sayacı her turda baştan başlar (app.bildirim).
    eksik_turu: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Staj sonu (app.staj_sonu): sicil fişi zarfının başkana elden verildiği gün, öğrencinin vlog bağlantısı
    zarf_teslim: Mapped[date | None] = mapped_column(Date)
    vlog_baglantisi: Mapped[str | None] = mapped_column(String(500))
    # Pazartesi dışı başlangıçta öğrencinin yazdığı sebep (15. madde; kararı komisyon verir)
    baslangic_sebebi: Mapped[str | None] = mapped_column(Text)
    # Geç başvuruya (54. madde, 10 gün kuralı) başkanın tanıdığı istisna; öğrenci görmez
    gec_istisna_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gec_istisna_veren_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    gec_istisna_notu: Mapped[str | None] = mapped_column(Text)
    # Komisyon "İncelemeye aldım" deyince başvuru kilitlenir; öğrenci artık geri çekemez
    incelemeye_alinma: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inceleyen_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    # Komisyonun defterde istediği düzeltme; öğrenci yeni defteri yükleyince boşalır
    defter_duzeltme: Mapped[str | None] = mapped_column(Text)
    defter_duzeltme_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Komisyonun stajı kapatması: "basarili" ya da "basarisiz", kabul edilen iş günü ve not
    staj_sonucu: Mapped[str | None] = mapped_column(String(20))
    kabul_gun: Mapped[int | None] = mapped_column(Integer)
    sonuc_notu: Mapped[str | None] = mapped_column(Text)
    sonuc_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sonuc_veren_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    # Danışmanın "OBS'ye işlendi" işareti (yalnızca tamamlanan stajda)
    obs_islendi: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    obs_isleyen_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    # Komisyonun "ıslak imzalı EK-1 teslim alındı" işareti (toplu imza akışının yerine)
    islak_ek1_teslim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    islak_ek1_alan_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))

    donem: Mapped[Donem] = relationship()
    ogrenci: Mapped[Kullanici] = relationship(foreign_keys=[ogrenci_id])
    belgeler: Mapped[list[Belge]] = relationship(back_populates="basvuru", order_by="Belge.id")


class Belge(Taban):
    __tablename__ = "belgeler"

    id: Mapped[int] = mapped_column(primary_key=True)
    basvuru_id: Mapped[int] = mapped_column(ForeignKey("basvurular.id", ondelete="CASCADE"), index=True)
    tur: Mapped[str] = mapped_column(String(10))                 # EK-1, EK-2, EK-1-imza, DEFTER, DEKONT, SICIL
    dosya_adi: Mapped[str] = mapped_column(String(100))          # veri/ altında rastgele ad
    ozgun_ad: Mapped[str | None] = mapped_column(String(200))    # yalnızca ekranda gösterilir
    ozet: Mapped[str] = mapped_column(String(64), index=True)    # içeriğin SHA-256 özeti
    mime_turu: Mapped[str] = mapped_column(String(50))
    boyut: Mapped[int] = mapped_column(BigInteger)
    yukleyen_id: Mapped[int] = mapped_column(ForeignKey("kullanicilar.id"))
    yukleme: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Sistemin "bugün"ü (app.saat): 54 numaralı kontrol onay tarihini ve 20 gün kuralını buna göre denetler
    yukleme_gunu: Mapped[date | None] = mapped_column(Date)
    # PDF iç yapısı incelendi mi (resimler tablosu dolu ya da boş); PDF değilse ya da incelenemediyse False
    pdf_incelendi: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    okuma_durumu: Mapped[str] = mapped_column(String(20), default=OkumaDurumu.sirada.value, index=True)
    okuma_denemesi: Mapped[int] = mapped_column(Integer, default=0)
    sonraki_deneme: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    okuma_hatasi: Mapped[str | None] = mapped_column(Text)
    sayfa_sayisi: Mapped[int | None] = mapped_column(Integer)    # yalnızca staj defterinde
    # Belgenin doğrulandığı form sürümü (indirilen_formlar.surum). Boşsa eski akışta yüklenmiş belgedir:
    # değerler belgeden okunur. Doluysa değerler öğrencinin girdiği bilgilerden gelir, belge onlarla doğrulanır.
    form_surumu: Mapped[int | None] = mapped_column(Integer)
    # PDF'in içindeki görünmez kimlik bulundu mu: "eslesti" (bu başvurunun bu sürümü) ya da "yok" (taranmış belge)
    form_kimligi: Mapped[str | None] = mapped_column(String(20))

    basvuru: Mapped[Basvuru] = relationship(back_populates="belgeler")
    okuma: Mapped[Okuma | None] = relationship(back_populates="belge", uselist=False)
    resimler: Mapped[list[BelgeResmi]] = relationship(order_by="BelgeResmi.id")


class BelgeResmi(Taban):
    """PDF içinde ayrı resim olarak eklenmiş görüntü (app.pdf_inceleme). Sayfa taramaları yazılmaz."""

    __tablename__ = "belge_resimleri"

    id: Mapped[int] = mapped_column(primary_key=True)
    belge_id: Mapped[int] = mapped_column(ForeignKey("belgeler.id", ondelete="CASCADE"), index=True)
    sayfa: Mapped[int] = mapped_column(Integer)
    ozet: Mapped[str] = mapped_column(String(64), index=True)    # resmin SHA-256 özeti
    oran: Mapped[float] = mapped_column(Float)                   # sayfada kapladığı alan oranı


class FormTaslagi(Taban):
    """Öğrencinin sistemde doldurduğu form (EK-1, EK-1A, EK-2). Yalnızca öğrencinin yazdıkları;
    hesaptan ve başvurudan gelen bilgiler (ad, numara, tarihler) basılırken eklenir (app.formlar)."""

    __tablename__ = "form_taslaklari"
    __table_args__ = (UniqueConstraint("basvuru_id", "tur"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    basvuru_id: Mapped[int] = mapped_column(ForeignKey("basvurular.id", ondelete="CASCADE"), index=True)
    tur: Mapped[str] = mapped_column(String(10))
    degerler: Mapped[Any] = mapped_column(SifreliFormDegerleri, default=dict)
    guncelleme: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IndirilenForm(Taban):
    """Öğrencinin indirdiği bir form sürümü. degerler: kâğıda basılan bütün bilgiler (girilen + hesap
    + başvuru). Bilgiler değişmeden yeniden indirilirse aynı sürüm verilir; değişince sürüm artar."""

    __tablename__ = "indirilen_formlar"
    __table_args__ = (UniqueConstraint("basvuru_id", "tur", "surum"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    basvuru_id: Mapped[int] = mapped_column(ForeignKey("basvurular.id", ondelete="CASCADE"), index=True)
    tur: Mapped[str] = mapped_column(String(10))
    surum: Mapped[int] = mapped_column(Integer)
    degerler: Mapped[Any] = mapped_column(SifreliFormDegerleri)
    ozet: Mapped[str] = mapped_column(String(64))       # degerler'in SHA-256 özeti (değişti mi?)
    indiren_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Okuma(Taban):
    __tablename__ = "okumalar"

    id: Mapped[int] = mapped_column(primary_key=True)
    belge_id: Mapped[int] = mapped_column(ForeignKey("belgeler.id", ondelete="CASCADE"), unique=True)
    saglayici: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(100))
    # Aynı dosya aynı ayarlarla yeniden yüklenirse bu anahtarla önceki okuma bulunur.
    onbellek_anahtari: Mapped[str] = mapped_column(String(64), index=True)
    onbellekten: Mapped[bool] = mapped_column(Boolean, default=False)
    # Modelin cevabı, olduğu gibi; yalnızca TC ve IBAN şifreli durur (app.sifreleme)
    veri: Mapped[Any] = mapped_column(SifreliOkumaVerisi)
    # Öğrencinin düzeltmeleri: {alan: {"deger": ..., "zaman": ...}}. Okunan değer veri'de kalır.
    duzeltmeler: Mapped[Any] = mapped_column(SifreliDuzeltmeler, default=dict)
    giris_token: Mapped[int] = mapped_column(Integer, default=0)
    cikis_token: Mapped[int] = mapped_column(Integer, default=0)
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    belge: Mapped[Belge] = relationship(back_populates="okuma")


class Onay(Taban):
    __tablename__ = "onaylar"

    id: Mapped[int] = mapped_column(primary_key=True)
    basvuru_id: Mapped[int] = mapped_column(ForeignKey("basvurular.id", ondelete="CASCADE"), index=True)
    ogrenci_id: Mapped[int] = mapped_column(ForeignKey("kullanicilar.id"))
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    bilgiler: Mapped[Any] = mapped_column(SifreliEk3Ozeti)   # onay anındaki EK-3 (TC ve IBAN şifreli)
    belge_idleri: Mapped[Any] = mapped_column(JSON)      # onay anındaki geçerli belgeler
    gecerli: Mapped[bool] = mapped_column(Boolean, default=True)
    sifirlanma_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sifirlanma_nedeni: Mapped[str | None] = mapped_column(Text)


class Izin(Taban):
    __tablename__ = "izinler"

    id: Mapped[int] = mapped_column(primary_key=True)
    basvuru_id: Mapped[int | None] = mapped_column(ForeignKey("basvurular.id", ondelete="CASCADE"), index=True)
    ogrenci_id: Mapped[int] = mapped_column(ForeignKey("kullanicilar.id"), index=True)
    tur: Mapped[str] = mapped_column(String(20))         # farkli_gun, gec_basvuru
    istenen_gun: Mapped[date | None] = mapped_column(Date)
    durum: Mapped[str] = mapped_column(String(20), default="bekliyor")  # bekliyor/onaylandi/reddedildi/iptal
    aciklama: Mapped[str | None] = mapped_column(Text)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cevaplayan_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    cevap_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cevap_notu: Mapped[str | None] = mapped_column(Text)


class Talep(Taban):
    """Onaylanıp büroya gitmiş başvuruda öğrencinin iptal ya da tarih değişikliği talebi
    (23 Aralık 2026). Sebep zorunludur; kararı komisyon verir."""

    __tablename__ = "talepler"

    id: Mapped[int] = mapped_column(primary_key=True)
    basvuru_id: Mapped[int] = mapped_column(ForeignKey("basvurular.id", ondelete="CASCADE"), index=True)
    ogrenci_id: Mapped[int] = mapped_column(ForeignKey("kullanicilar.id"))
    tur: Mapped[str] = mapped_column(String(20))              # iptal, tarih
    sebep: Mapped[str] = mapped_column(Text)
    yeni_baslangic: Mapped[date | None] = mapped_column(Date)   # yalnızca tarih değişikliğinde
    yeni_cumartesi: Mapped[bool | None] = mapped_column(Boolean)
    durum: Mapped[str] = mapped_column(String(20), default="bekliyor")   # bekliyor, kabul, ret
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    karar_veren_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    karar_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    karar_notu: Mapped[str | None] = mapped_column(Text)


class KontrolMaddesi(Taban):
    __tablename__ = "kontrol_maddeleri"
    __table_args__ = (UniqueConstraint("donem_id", "no"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    donem_id: Mapped[int] = mapped_column(ForeignKey("donemler.id", ondelete="CASCADE"), index=True)
    no: Mapped[int] = mapped_column(Integer)
    belge: Mapped[str] = mapped_column(String(50))
    aciklama: Mapped[str] = mapped_column(String(300))
    karar_veren: Mapped[str] = mapped_column(String(50))
    sorun_olursa: Mapped[str] = mapped_column(String(20))   # mesaj, soru, hocaya_duser, durur
    sabit: Mapped[bool] = mapped_column(Boolean, default=False)
    acik: Mapped[bool] = mapped_column(Boolean, default=True)


class KontrolSonucuKaydi(Taban):
    __tablename__ = "kontrol_sonuclari"
    __table_args__ = (UniqueConstraint("basvuru_id", "madde_no"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    basvuru_id: Mapped[int] = mapped_column(ForeignKey("basvurular.id", ondelete="CASCADE"), index=True)
    madde_no: Mapped[int] = mapped_column(Integer)
    sonuc: Mapped[str] = mapped_column(String(20))   # gecti, ogrenci_duzeltmeli, hocaya_duser, durur
    mesaj: Mapped[str | None] = mapped_column(Text)
    alanlar: Mapped[Any] = mapped_column(JSON, default=list)   # [{"belge": "EK-1", "alan": "..."}]
    duzeltilebilir: Mapped[bool] = mapped_column(Boolean, default=True)
    # Hocaya düşen madde bu başvuruya özgü mü (rutin bakılanlardan ayrı tutulur)
    dikkat: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IslemKaydi(Taban):
    __tablename__ = "islem_kaydi"

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))   # boşsa sistem
    basvuru_id: Mapped[int | None] = mapped_column(ForeignKey("basvurular.id", ondelete="CASCADE"), index=True)
    belge_id: Mapped[int | None] = mapped_column(ForeignKey("belgeler.id", ondelete="CASCADE"))
    islem: Mapped[str] = mapped_column(String(40))
    eski: Mapped[str | None] = mapped_column(String(100))
    yeni: Mapped[str | None] = mapped_column(String(100))
    neden: Mapped[str | None] = mapped_column(Text)
    ayrinti: Mapped[Any] = mapped_column(JSON, nullable=True)
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- Portal ve chatbot (5. aşama) -------------------------------------------------


class Duyuru(Taban):
    __tablename__ = "duyurular"

    id: Mapped[int] = mapped_column(primary_key=True)
    baslik: Mapped[str] = mapped_column(String(200))
    metin: Mapped[str] = mapped_column(Text)
    acik: Mapped[bool] = mapped_column(Boolean, default=True)
    olusturan_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    guncelleyen_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    guncelleme: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    kapatan_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    kapanis: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SoruDurumu(str, enum.Enum):
    """Soru-cevap (hoca_kararlari 10. bölüm)."""
    onayli = "onayli"                          # daha önce onaylanmış aynı sorunun cevabı gösterildi
    yz_cevabi = "yz_cevabi"                    # yapay zekâ kaynaklardan cevapladı; komisyon onaylar ya da değiştirir
    komisyonda = "komisyonda"                  # yapay zekâ emin değildi ya da öğrenci iletti
    komisyon_cevapladi = "komisyon_cevapladi"  # onaylı cevap; herkese açık listede ve kaynakta
    alakasiz = "alakasiz"                      # stajla ilgisiz, reddedildi


class SohbetSorusu(Taban):
    __tablename__ = "sohbet_sorulari"

    id: Mapped[int] = mapped_column(primary_key=True)
    soru: Mapped[str] = mapped_column(Text)
    soran_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"), index=True)  # boşsa girişsiz
    durum: Mapped[str] = mapped_column(String(20), index=True)
    # Komisyona neden düştü: emin_degil, gecersiz_kaynak, servis_hatasi, ogrenci_iletti; reddedildiyse alakasiz
    neden: Mapped[str | None] = mapped_column(String(30))
    cevap: Mapped[str | None] = mapped_column(Text)                       # yapay zekânın cevabı
    # Cevabın geldiği parçalar: [{"parca_id", "kaynak", "bolum"}]; komisyona düştüyse modele gidenler
    kaynaklar: Mapped[Any] = mapped_column(JSON, default=list)
    saglayici: Mapped[str | None] = mapped_column(String(20))
    model: Mapped[str | None] = mapped_column(String(100))
    giris_token: Mapped[int] = mapped_column(Integer, default=0)
    cikis_token: Mapped[int] = mapped_column(Integer, default=0)
    hoca_cevabi: Mapped[str | None] = mapped_column(Text)                 # komisyonun onayladığı cevap
    cevaplayan_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    cevap_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Onaylı cevap herkese açık listede ve kaynakta mı (komisyon "Listeden kaldır" derse False)
    kaynak_olsun: Mapped[bool] = mapped_column(Boolean, default=False)
    # Gösterilen onaylı cevabın sorusu (durum onayli iken)
    onayli_soru_id: Mapped[int | None] = mapped_column(ForeignKey("sohbet_sorulari.id", ondelete="SET NULL"))
    iletildi: Mapped[bool] = mapped_column(Boolean, default=False)        # öğrenci "Komisyona ilet" dedi
    ice_aktarildi: Mapped[bool] = mapped_column(Boolean, default=False)   # geçmiş yıllardan CSV/Excel ile geldi
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    soran: Mapped[Kullanici | None] = relationship(foreign_keys=[soran_id])
    onayli_soru: Mapped["SohbetSorusu | None"] = relationship(remote_side=[id], foreign_keys=[onayli_soru_id])


class PushAboneligi(Taban):
    """Bu cihazda bildirim (web push): tarayıcının bildirim servisindeki aboneliği. Bir kullanıcının
    birden çok cihazı olabilir; servis "artık yok" derse kayıt silinir (app.bildirim.push)."""

    __tablename__ = "push_abonelikleri"

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_id: Mapped[int] = mapped_column(ForeignKey("kullanicilar.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KaynakBelge(Taban):
    """Soru-cevabın kaynağı olarak komisyonun yüklediği belge (yönerge, el kitabı...). Dosya veri/ altında;
    metni çıkarılıp kaynak parçalarına bölünür."""

    __tablename__ = "kaynak_belgeler"

    id: Mapped[int] = mapped_column(primary_key=True)
    ad: Mapped[str] = mapped_column(String(200))
    dosya_yolu: Mapped[str] = mapped_column(String(300))
    mime_turu: Mapped[str] = mapped_column(String(100))
    boyut: Mapped[int] = mapped_column(Integer)
    karakter: Mapped[int] = mapped_column(Integer, default=0)    # çıkarılan metnin uzunluğu
    yukleyen_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id"))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KaynakParcasi(Taban):
    __tablename__ = "kaynak_parcalari"
    __table_args__ = (Index("ix_kaynak_parcalari_arama", "arama", postgresql_using="gin"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kaynak: Mapped[str] = mapped_column(String(20), index=True)   # ayarlar, belge, duyuru, hoca_cevabi
    ref_id: Mapped[int | None] = mapped_column(Integer)           # belge, duyuru ya da soru numarası
    bolum: Mapped[str] = mapped_column(Text)                      # ekranda gösterilen bölüm adı
    sira: Mapped[int] = mapped_column(Integer, default=0)
    metin: Mapped[str] = mapped_column(Text)
    ozet: Mapped[str | None] = mapped_column(String(64))          # güncel_ayarlar.md'nin SHA-256 özeti
    arama: Mapped[Any] = mapped_column(TSVECTOR)


# --- Bildirim (6. aşama) ------------------------------------------------------------


class TelegramKodu(Taban):
    """Telegram bağlama kodu. Kodun kendisi değil özeti saklanır; süresi dolar, bir kez kullanılır."""

    __tablename__ = "telegram_kodlari"

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_id: Mapped[int] = mapped_column(ForeignKey("kullanicilar.id", ondelete="CASCADE"), index=True)
    kod_ozeti: Mapped[str] = mapped_column(String(64), unique=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    son_gecerlilik: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kullanildi: Mapped[bool] = mapped_column(Boolean, default=False)
    iptal: Mapped[bool] = mapped_column(Boolean, default=False)


class Bildirim(Taban):
    """Öğrenciye giden her mesaj. Önce "bekliyor" olarak yazılır, sonra gönderilir (app.bildirim).

    anahtar tekildir: aynı mesaj (ör. bir başvurunun 2. hatırlatması) iki kez yazılamaz, iki kez gitmez.
    Giriş kodu mesajının metni kaydedilmez."""

    __tablename__ = "bildirimler"

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_id: Mapped[int | None] = mapped_column(ForeignKey("kullanicilar.id", ondelete="CASCADE"), index=True)
    basvuru_id: Mapped[int | None] = mapped_column(ForeignKey("basvurular.id", ondelete="CASCADE"), index=True)
    tur: Mapped[str] = mapped_column(String(40))
    anahtar: Mapped[str] = mapped_column(String(150), unique=True)
    kanal: Mapped[str] = mapped_column(String(20))            # telegram ya da eposta (çok eski kayıtlarda whatsapp)
    konu: Mapped[str] = mapped_column(String(200))
    metin: Mapped[str] = mapped_column(Text)
    durum: Mapped[str] = mapped_column(String(20), default="bekliyor")   # bekliyor, gonderildi, hata
    deneme: Mapped[int] = mapped_column(Integer, default=0)
    hata: Mapped[str | None] = mapped_column(String(300))
    gun: Mapped[date] = mapped_column(Date)                    # sistemin "bugün"ü (hatırlatma aralığı buna göre)
    ayrinti: Mapped[Any] = mapped_column(JSON, nullable=True)  # madde numaraları, hatırlatma sırası
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    gonderim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
