// "Staj süreci" sayfasının 17 adımı. Adımların tek kaynağı bu dosya: hocanın listesi gelirse
// yalnızca burası değişir. Metin yol_haritası.md 2. bölümden ve güncel_ayarlar.md'den çıkarıldı
// (19 Aralık 2026'da onaylandı).
//
// Metindeki {ad} yer tutucuları dönemin ayarlarından doldurulur (panelde değişince sayfa da değişir):
//   {basvuru_donemi}, {en_erken} dönemden; diğerleri ayar adlarıdır (zorunlu_staj_sayisi,
//   staj_suresi_is_gunu, donem_ici_basvuru_son_gun, teslim_en_az_gun_once, ucret_alt_sinir_yuzde,
//   teslim_suresi_gun, vlog_en_az_dakika).
// "sart" verilen cümle, o şart panelde kapalıysa görünmez (ek2, staj_defteri, vlog, banka_dekontu, sicil_fisi).

export type Cumle = { metin: string; sart?: string };
export type Adim = { baslik: string; cumleler: Cumle[]; sart?: string };

export const STAJ_SURECI: Adim[] = [
  {
    baslik: "Başvuru tarihlerine bak",
    cumleler: [
      { metin: "Yaz stajı başvurusu herkes için tek dönemde yapılır. Stajına farklı tarihte başlayacaksan da aynı dönemde başvurursun." },
      { metin: "Dönem içi stajda başvuru her ayın {donem_ici_basvuru_son_gun}. gününe kadardır." },
      { metin: "Bu dönemin tarihleri: {basvuru_donemi}." },
    ],
  },
  {
    baslik: "Okul e-postanla giriş yap",
    cumleler: [{ metin: "E-postana gelen kodla girersin. Telefon numaranı yazarsın. İstersen ana sayfandan Telegram'ını bağlar, bildirimleri oradan alırsın." }],
  },
  {
    baslik: "Staj türünü seç",
    cumleler: [
      { metin: "Yaz stajı mı dönem içi staj mı, kaçıncı stajın olduğunu seçersin." },
      { metin: "Zorunlu staj sayısı {zorunlu_staj_sayisi}, bir stajın süresi {staj_suresi_is_gunu} iş günüdür." },
    ],
  },
  {
    baslik: "Başlangıç gününü seç",
    cumleler: [
      { metin: "Yaz stajı bahar bütünlemesi bitmeden başlayamaz. Staj pazartesi başlar; en erken başlangıç {en_erken}." },
      { metin: "Bitiş gününü sistem hesaplar. İşyeri cumartesi çalışıyorsa cumartesi sayılır. Pazar, resmi tatil ve tatil öncesi yarım gün sayılmaz." },
    ],
  },
  {
    baslik: "Pazartesi dışı bir gün seçersen sebebini yaz",
    cumleler: [
      { metin: "Hafta içi başka bir iş günü de seçebilirsin; bütünleme bitmiş olmalı. Önceden izin alman gerekmez." },
      { metin: "Sistem seni uyarır ve sebebini yazmanı ister. Sebebini komisyon görür, kararı komisyon verir." },
    ],
  },
  {
    baslik: "Doğru formu indir",
    cumleler: [{ metin: "Yaz stajında EK-1, dönem içi stajda EK-1A kullanılır. Ana sayfadaki güncel sürümü kullan; eski sürüm kabul edilmez." }],
  },
  {
    baslik: "Formu doldur",
    cumleler: [
      { metin: "Faks, ilk stajda \"önceki staj\" alanı ve komisyonun dolduracağı bölümler boş kalabilir. Diğer bütün alanlar zorunludur." },
      { metin: "Yalnızca \"-\" ya da \"yok\" yazmak alanı boş bırakmak sayılır." },
    ],
  },
  {
    baslik: "İşyerine imzalat ve kaşelet",
    cumleler: [
      { metin: "İmza ve kaşe ıslak olmalı, resim olarak yapıştırılmamalı." },
      { metin: "İşyeri yazılım ya da donanım alanında çalışmalı ve en az bir bilgisayar ya da yazılım mühendisi bulunmalı." },
    ],
  },
  {
    baslik: "EK-1'i yükle",
    cumleler: [
      { metin: "Formu staj başlangıcından en az {teslim_en_az_gun_once} gün önce yükle." },
      { metin: "Daha geç yüklersen başvurun yine gider ama stajın geçersiz sayılabilir; kararı komisyon verir." },
      { metin: "Sistem belgeyi okur, boş ya da hatalı alanları hemen gösterir." },
    ],
  },
  {
    baslik: "Eksikleri düzelt",
    cumleler: [{ metin: "Yanlış okunan bilgiyi ekranda düzeltirsin. Formun kendisi yanlışsa yeni belge yüklersin." }],
  },
  {
    baslik: "Ücret alıyorsan EK-2'yi yükle",
    sart: "ek2",
    cumleler: [
      { metin: "EK-1'de ücret sorusuna \"Evet\" dediysen EK-2 istenir, kamu kurumunda staj yapsan da." },
      { metin: "Ücret, net asgari ücretin en az yüzde {ucret_alt_sinir_yuzde} kadarı olmalıdır." },
    ],
  },
  {
    baslik: "EK-3'ü kontrol et ve gönder",
    cumleler: [
      { metin: "EK-3'ü sistem doldurur. Emin olunmayan bilgiler işaretli görünür." },
      { metin: "Kontrol edip \"Okudum, onayladım\" kutusunu işaretlersin ve hepsi tek seferde gider. Onaydan sonra belge değişirse onay sıfırlanır." },
    ],
  },
  {
    baslik: "Hocanın kararını bekle",
    cumleler: [{ metin: "Hoca onaylar, düzeltme ister ya da reddeder. Düzeltme isterse gerekçesini ana sayfanda görür, düzeltip yeniden gönderirsin." }],
  },
  {
    baslik: "İmzalı EK-1'ini al",
    cumleler: [
      { metin: "Hoca onaylanan formları toplu imzalar. İmzalı EK-1 sonuç ekranında görünür." },
      { metin: "Staja 10 gün kala onay gelmediyse komisyona yaz." },
    ],
  },
  {
    baslik: "SGK kaydını kontrol et",
    cumleler: [
      { metin: "Staja 3 gün kala e-Devlet'ten SGK kaydına bak." },
      { metin: "Tarih değişikliğini ya da vazgeçtiğini en az 5 gün önce dilekçeyle bildir." },
      { metin: "Yurt dışı stajında SGK adımı yoktur." },
    ],
  },
  {
    baslik: "Stajını yap, defterini tut",
    cumleler: [
      { metin: "Her staj günü için en az bir sayfa yaz, 12 punto. Her sayfa işyerince imzalı ve kaşeli olsun.", sart: "staj_defteri" },
      { metin: "En az {vlog_en_az_dakika} dakikalık bir vlog hazırla; ilk, orta ve son günden bölümler olsun. Bağlantısını ve karekodunu defterin son sayfasına koy.", sart: "vlog" },
    ],
  },
  {
    baslik: "Staj sonu belgelerini teslim et",
    cumleler: [
      { metin: "Defterini {teslim_suresi_gun} gün içinde yükle: yaz stajında güz yarıyılının başladığı günden, dönem içi stajda bitişten sayılır.", sart: "staj_defteri" },
      { metin: "Vlog bağlantın da defterinle birlikte teslim edilir.", sart: "vlog" },
      { metin: "EK-2 verdiysen banka dekontunu da yükle.", sart: "banka_dekontu" },
      { metin: "Sicil fişini işyeri doldurur; kapalı zarfla elden komisyona teslim edersin, içeriğini göremezsin.", sart: "sicil_fisi" },
      { metin: "Hoca değerlendirir, sonuç OBS'ye geçer." },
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
export function gorunenAdimlar(sartlar: Record<string, boolean>): Adim[] {
  const acik = (s?: string) => !s || sartlar[s] !== false;
  return STAJ_SURECI.filter((a) => acik(a.sart))
    .map((a) => ({ ...a, cumleler: a.cumleler.filter((c) => acik(c.sart)) }))
    .filter((a) => a.cumleler.length > 0);
}
