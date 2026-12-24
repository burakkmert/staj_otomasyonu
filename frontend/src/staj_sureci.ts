// "Staj süreci" sayfasının adımları (taslak 10). Adımların tek kaynağı bu dosya. Kurallar
// docs/hoca_kararlari.md'den (23 Aralık 2026): başvuru 10 gün önce, pazartesi dışı başlangıçta yalnızca sebep,
// geri çekme, formlar sistemde doldurulur, EK-1'in aslı ve sicil fişi elden teslim, teslim süresi 30 gün.
//
// Metindeki {ad} yer tutucuları dönemin ayarlarından doldurulur (panelde değişince sayfa da değişir):
//   {basvuru_donemi}, {en_erken} dönemden; diğerleri ayar adlarıdır (zorunlu_staj_sayisi,
//   staj_suresi_is_gunu, donem_ici_basvuru_son_gun, teslim_en_az_gun_once, ucret_alt_sinir_yuzde,
//   teslim_suresi_gun, vlog_en_az_dakika).
// "sart" verilen cümle, o şart panelde kapalıysa görünmez (ek2, staj_defteri, vlog, banka_dekontu, sicil_fisi).

export type Cumle = { metin: string; sart?: string };
export type Adim = { baslik: string; cumleler: Cumle[]; sart?: string };
export type Bolum = { baslik: string; adimlar: Adim[] };

export const STAJ_SURECI: Bolum[] = [
  {
    baslik: "Başvurudan önce",
    adimlar: [
      {
        baslik: "İşyerini bulun",
        cumleler: [{ metin: "İşyeri yazılım ya da donanım alanında çalışmalı ve en az bir bilgisayar ya da yazılım mühendisi bulunmalıdır." }],
      },
      {
        baslik: "Başvuru tarihlerine bakın",
        cumleler: [
          { metin: "Yaz stajı başvuruları: {basvuru_donemi}. Dönem içi stajda başvuru her ayın {donem_ici_basvuru_son_gun}. gününe kadardır." },
          { metin: "Başvurunuzu staj başlangıcından en az {teslim_en_az_gun_once} gün önce gönderin. Daha geç gönderilen başvuru da alınır; ancak stajınız geçersiz sayılabilir ve kararı komisyon verir." },
        ],
      },
    ],
  },
  {
    baslik: "Başvuru",
    adimlar: [
      {
        baslik: "Sisteme giriş yapın",
        cumleler: [{ metin: "Kullanıcı adınız öğrenci numaranızdır. Giriş kodu okul e-posta adresinize gönderilir." }],
      },
      {
        baslik: "Staj günlerini seçin",
        cumleler: [
          { metin: "Zorunlu staj sayısı {zorunlu_staj_sayisi}, bir stajın süresi {staj_suresi_is_gunu} iş günüdür. Bitiş gününü sistem hesaplar; en erken başlangıç {en_erken}." },
          { metin: "İşyeri cumartesi çalışıyorsa cumartesi günleri sayılır; bunu beyan etmeniz yeterlidir. Pazar, resmî tatil ve tatil öncesi yarım gün sayılmaz." },
          { metin: "Pazartesi dışında bir gün seçerseniz sebebini yazmanız istenir; önceden izin almanız gerekmez, kararı komisyon verir." },
        ],
      },
      {
        baslik: "Formları sistemde doldurun",
        cumleler: [
          { metin: "Yaz stajında EK-1, dönem içi stajda EK-1A bilgilerini sistemde girersiniz. Hatalı alan varsa form indirilemez." },
          { metin: "Ücret alıyorsanız EK-2 de doldurulur. Ücret, net asgari ücretin en az yüzde {ucret_alt_sinir_yuzde} kadarı olmalıdır.", sart: "ek2" },
        ],
      },
      {
        baslik: "İndirin, imzalatın ve yükleyin",
        cumleler: [
          { metin: "Formu PDF olarak indirin, işyerine imzalatıp kaşeletin, kendiniz imzalayıp tarihini yazın, taratıp sisteme yükleyin." },
          { metin: "Sistem belgenin girdiğiniz bilgilerle aynı olduğunu ve imza ile kaşenin ıslak olduğunu kontrol eder; eksikleri hemen gösterir." },
        ],
      },
      {
        baslik: "EK-3'ü onaylayın ve gönderin",
        cumleler: [
          { metin: "EK-3'ü sistem doldurur; bilgileri kontrol edip onaylarsınız ve başvurunuz tek seferde gönderilir." },
          { metin: "Bilgileriniz sonradan değişirse formu yeniden indirip imzalatmanız gerekir; eski belge geçersiz olur." },
        ],
      },
      {
        baslik: "Komisyonun kararını bekleyin",
        cumleler: [
          { metin: "Komisyon başvurunuzu incelemeye alana kadar başvurunuzu geri çekebilirsiniz." },
          { metin: "Komisyon onaylar, düzeltme ister ya da reddeder; her kararda size bildirim gönderilir." },
        ],
      },
      {
        baslik: "EK-1'in aslını teslim edin",
        cumleler: [{ metin: "Islak imzalı ve kaşeli EK-1'in aslını komisyona elden teslim edin. Komisyon teslim aldığını sistemde işaretler." }],
      },
    ],
  },
  {
    baslik: "Staj sırasında",
    adimlar: [
      {
        baslik: "SGK girişinizi kontrol edin",
        cumleler: [
          { metin: "SGK girişini staj bürosu yapar. Staja 3 gün kala e-Devlet'ten kaydınızı kontrol edin; kayıt görünmüyorsa staja başlamadan komisyona yazın." },
          { metin: "Yurt dışı stajında SGK adımı yoktur." },
        ],
      },
      {
        baslik: "Değişikliği zamanında bildirin",
        cumleler: [{ metin: "Staj onaylandıktan sonra iptal ya da tarih değişikliği için sistemden talep açabilirsiniz. Sebep zorunludur (işyerinden kaynaklı ya da sağlık gibi geçerli bir sebep); kararı komisyon verir." }],
      },
      {
        baslik: "Defterinizi tutun",
        sart: "staj_defteri",
        cumleler: [
          { metin: "Bölümün defter kapağı ve sayfa şablonunu kullanın. Her staj günü için en az bir sayfa yazın; sayfalar işyerince imzalanıp kaşelenmelidir.", sart: "staj_defteri" },
          { metin: "En az {vlog_en_az_dakika} dakikalık bir vlog hazırlayın; ilk, orta ve son günden bölümler olsun.", sart: "vlog" },
        ],
      },
    ],
  },
  {
    baslik: "Staj bitince",
    adimlar: [
      {
        baslik: "Sicil fişini teslim edin",
        sart: "sicil_fisi",
        cumleler: [{ metin: "İşyerinin doldurduğu sicil fişini kapalı zarfla komisyona elden teslim edin. Komisyon fişi sisteme yükler; içeriğini göremezsiniz." }],
      },
      {
        baslik: "Staj sonu belgelerini yükleyin",
        cumleler: [
          { metin: "Son gün: yaz stajında güz yarıyılı başladıktan sonra {teslim_suresi_gun} gün, dönem içi stajda staj bittikten sonra {teslim_suresi_gun} gün." },
          { metin: "Staj defterinin taranmış halini tek PDF olarak yükleyin.", sart: "staj_defteri" },
          { metin: "Vlog bağlantınızı yazın.", sart: "vlog" },
          { metin: "EK-2 verdiyseniz ücretin yattığını gösteren banka dekontunu yükleyin.", sart: "banka_dekontu" },
        ],
      },
      {
        baslik: "Sonucunuzu görün",
        cumleler: [{ metin: "Komisyon değerlendirir ve stajı kapatır. Staj başarılıysa danışmanınız sonucu OBS'ye işler." }],
      },
    ],
  },
];

/** {ad} yer tutucularını doldurur; değeri olmayan yer tutucu "—" olur. */
export function doldur(metin: string, degerler: Record<string, string | number | null | undefined>): string {
  return metin.replace(/\{(\w+)\}/g, (_, ad: string) => {
    const d = degerler[ad];
    return d === null || d === undefined || d === "" ? "—" : String(d);
  });
}

/** Panelde kapalı şartların cümlelerini (ve bütün cümleleri kalkan adımları) çıkarır. */
export function gorunenBolumler(sartlar: Record<string, boolean>): Bolum[] {
  const acik = (s?: string) => !s || sartlar[s] !== false;
  const vlog = acik("vlog");
  return STAJ_SURECI.map((b) => ({
    ...b,
    adimlar: b.adimlar
      // Defter kapalı ama vlog açıksa "Defterinizi tutun" adımı vlog cümlesiyle kalır
      .filter((a) => acik(a.sart) || (a.sart === "staj_defteri" && vlog))
      .map((a) => ({ ...a, cumleler: a.cumleler.filter((c) => acik(c.sart)) }))
      .filter((a) => a.cumleler.length > 0),
  })).filter((b) => b.adimlar.length > 0);
}
