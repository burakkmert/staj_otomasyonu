// Hoca: başvuru inceleme (taslak 6). Solda belge, sağda okunan bilgiler ve kontrol sonuçları.
// Telefonda belge ve bilgiler alt alta. Karar (onayla / düzeltme iste / reddet) yalnızca komisyon başkanında;
// düzeltme ve ret için gerekçe zorunlu. Her durum geçişi kim, ne zaman, neden bilgisiyle altta listelenir.
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  basvuruIncele, belgeAdresi, gecIstisnaTani, kararVer, type DenetimMaddesi, type Inceleme as IncelemeVerisi, type Karar, type Kontrol,
} from "../../api";
import { gunAy, gunSaat, okunur, tamTarih } from "../../bicim";
import { BELGE_ADI, type BelgeTuru, type Renk } from "../../durum";
import { Kutu, Rozet, Yukleniyor } from "../../ortak";
import { ADRESLER, Bag } from "../../yonlendirme";

const SONUC: Record<Kontrol["sonuc"], [string, Renk]> = {
  gecti: ["Geçti", "tamam"],
  ogrenci_duzeltmeli: ["Öğrenci düzeltmeli", "hata"],
  hocaya_duser: ["Sana düşüyor", "uyari"],
  durur: ["Durdu", "hata"],
};

const DURUM_RENGI: Record<string, Renk> = {
  komisyonda: "bilgi", onaylandi: "tamam", duzeltme_istendi: "uyari", reddedildi: "hata",
};

/** Geç başvuru (EK-1 staj başlangıcından 10 günden az önce yüklendi): başkan istisna tanıyabilir.
 *  Öğrenci istisnayı görmez; istisna işlem kaydına yazılır. */
function GecBasvuru({ veri, degisti }: { veri: IncelemeVerisi; degisti: (v: IncelemeVerisi) => void }) {
  const [not, setNot] = useState("");
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  if (!veri.gec_basvuru && !veri.gec_istisna) return null;

  async function tani(e: FormEvent) {
    e.preventDefault();
    setBekle(true);
    setHata("");
    try {
      degisti(await gecIstisnaTani(veri.id, not.trim() || null));
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  if (veri.gec_istisna) {
    return (
      <Kutu renk="tamam" baslik="Geç başvuruya istisna tanındı">
        {veri.gec_istisna.veren} · {gunSaat(veri.gec_istisna.zaman)}
        {veri.gec_istisna.not && <div>Not: “{veri.gec_istisna.not}”</div>}
      </Kutu>
    );
  }
  return (
    <Kutu renk="uyari" baslik="Geç başvuru">
      <p>EK-1 staj başlangıcından en az 10 gün önce yüklenmedi. Öğrenciye “Stajınız geçersiz sayılabilir” uyarısı gösterildi.</p>
      {veri.istisna_taninabilir && (
        <form className="duzeltme" onSubmit={tani} noValidate>
          <label>
            Not (isteğe bağlı, öğrenci görmez)
            <textarea rows={2} maxLength={1000} value={not} onChange={(e) => setNot(e.target.value)} />
          </label>
          {hata && <Kutu renk="hata">{hata}</Kutu>}
          <div className="dugmeler">
            <button type="submit" className="dugme kucuk" disabled={bekle}>İstisna tanı</button>
          </div>
        </form>
      )}
    </Kutu>
  );
}

function Belge({ tur, veri }: { tur: BelgeTuru; veri: IncelemeVerisi }) {
  const belge = veri.belgeler[tur];
  if (!belge) return null;
  const adres = belgeAdresi(belge.id);
  const id = `belge-${tur}`;
  return (
    <section className="kart belge-kart" aria-labelledby={id}>
      <div className="kart-basi">
        <h2 id={id}>{BELGE_ADI[tur]}</h2>
        {veri.belge_acabilir && <a href={adres} target="_blank" rel="noopener">Yeni sekmede aç</a>}
      </div>
      {veri.belge_acabilir ? (
        belge.mime_turu === "application/pdf" ? (
          <iframe className="belge-gorunum" src={adres} title={`Öğrencinin yüklediği ${BELGE_ADI[tur]}`} />
        ) : (
          <img className="belge-gorunum" src={adres} alt={`Öğrencinin yüklediği ${BELGE_ADI[tur]}`} />
        )
      ) : (
        <Kutu renk="bilgi">Belgeyi yalnızca komisyon başkanı açabilir. Okunan bilgiler sağda.</Kutu>
      )}
      <div className="soluk">{belge.ad} · {gunSaat(belge.yukleme)} yüklendi</div>
    </section>
  );
}

function KararFormu({ veri, karar, vazgec, bitti }: {
  veri: IncelemeVerisi; karar: Exclude<Karar, "onayla">; vazgec: () => void; bitti: (v: IncelemeVerisi) => void;
}) {
  const [metin, setMetin] = useState("");
  const [hata, setHata] = useState("");
  const [bekle, setBekle] = useState(false);
  const kutu = useRef<HTMLTextAreaElement>(null);

  async function gonder(e: FormEvent) {
    e.preventDefault();
    if (!metin.trim()) {
      setHata(karar === "reddet" ? "Ret nedenini yaz; öğrenci bunu görecek." : "Öğrencinin neyi düzelteceğini yaz.");
      kutu.current?.focus();
      return;
    }
    setBekle(true);
    setHata("");
    try {
      bitti(await kararVer(veri.id, karar, metin.trim()));
    } catch (err) {
      setHata((err as Error).message);
      setBekle(false);
    }
  }

  return (
    <form className="dikey" onSubmit={gonder} noValidate>
      <label>
        {karar === "reddet" ? "Ret nedeni (zorunlu)" : "Öğrenci neyi düzeltsin? (zorunlu)"}
        <textarea ref={kutu} rows={4} maxLength={2000} value={metin} onChange={(e) => setMetin(e.target.value)} autoFocus
          aria-invalid={!!hata} aria-describedby={hata ? "karar-hata" : undefined} />
      </label>
      {hata && <div id="karar-hata"><Kutu renk="hata">{hata}</Kutu></div>}
      <div className="dugmeler">
        <button type="submit" className="dugme" disabled={bekle}>Öğrenciye gönder</button>
        <button type="button" className="ikincil" onClick={vazgec}>Vazgeç</button>
      </div>
    </form>
  );
}

function KararBolumu({ veri, degisti }: { veri: IncelemeVerisi; degisti: (v: IncelemeVerisi) => void }) {
  const [form, setForm] = useState<Exclude<Karar, "onayla"> | null>(null);
  const [hata, setHata] = useState("");
  const [sonuc, setSonuc] = useState("");
  const [bekle, setBekle] = useState(false);
  const baslik = useRef<HTMLHeadingElement>(null);

  function bitti(v: IncelemeVerisi, mesaj: string) {
    setForm(null);
    setSonuc(mesaj);
    degisti(v);
    baslik.current?.focus();
  }

  async function onayla() {
    setBekle(true);
    setHata("");
    try {
      bitti(await kararVer(veri.id, "onayla", null), "Başvuru onaylandı.");
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setBekle(false);
    }
  }

  return (
    <section className="kart" aria-labelledby="karar-baslik">
      <h2 id="karar-baslik" ref={baslik} tabIndex={-1}>Kararın</h2>
      {sonuc && <Kutu renk="tamam">{sonuc}</Kutu>}
      {hata && <Kutu renk="hata">{hata}</Kutu>}
      {veri.karar_verebilir && !form && (
        <div className="dugmeler">
          <button type="button" className="dugme" disabled={bekle} onClick={onayla}>Onayla</button>
          <button type="button" className="ikincil" onClick={() => setForm("duzeltme")}>Düzeltme iste</button>
          <button type="button" className="ikincil" onClick={() => setForm("reddet")}>Reddet</button>
        </div>
      )}
      {veri.karar_verebilir && form && (
        <KararFormu veri={veri} karar={form} vazgec={() => setForm(null)}
          bitti={(v) => bitti(v, form === "reddet" ? "Başvuru reddedildi." : "Düzeltme istendi; öğrenci gerekçeni görecek.")} />
      )}
      {!veri.karar_verebilir && !sonuc && (
        <p className="soluk">
          {veri.belge_acabilir
            ? `Bu başvuru "${veri.durum_metni}" durumunda; yalnızca komisyondaki başvuruya karar verilir.`
            : "Kararı komisyon başkanı verir."}
        </p>
      )}
    </section>
  );
}

function Duzeltilenler({ veri }: { veri: IncelemeVerisi }) {
  if (veri.duzeltilen_bilgiler.length === 0) return null;
  const etiket = (tur: string, alan: string) => {
    const b = veri.belgeler[tur as BelgeTuru];
    return b?.alanlar?.[alan]?.etiket ?? b?.isaretler?.[alan]?.etiket ?? alan;
  };
  return (
    <section className="kart vurgulu" aria-labelledby="duzeltilen-baslik">
      <h2 id="duzeltilen-baslik">Öğrencinin düzelttiği bilgiler</h2>
      {veri.duzeltilen_bilgiler.map((d) => (
        <div key={`${d.belge}-${d.alan}`} className="karsilastir">
          <h3>{d.belge}: {etiket(d.belge, d.alan)}</h3>
          <dl>
            <div><dt>Formdan okunan</dt><dd>{d.okunan ? okunur(d.alan, d.okunan) : "Boş"}</dd></div>
            <div><dt>Öğrencinin yazdığı</dt><dd>{d.duzeltilen === "var" ? "Formumda var" : d.duzeltilen ? okunur(d.alan, d.duzeltilen) : "Boş"}</dd></div>
          </dl>
        </div>
      ))}
      <p className="ipucu">Formda ne yazdığına belgeden bak; form öğrencinin yazdığını tutmuyorsa düzeltme iste.</p>
    </section>
  );
}

function Maddeler({ baslik, kontroller, aciklama, renk }: { baslik: string; kontroller: Kontrol[]; aciklama?: string; renk?: Renk }) {
  if (kontroller.length === 0) return null;
  const id = `madde-${baslik.replace(/\s+/g, "-").toLowerCase()}`;
  return (
    <section className="kart" aria-labelledby={id}>
      <h2 id={id}>{baslik}</h2>
      {aciklama && <p className="ipucu">{aciklama}</p>}
      <ul className="maddeler">
        {kontroller.map((k) => (
          <li key={k.no}>
            <span className="madde-no">{k.no}.</span>
            <div>
              <div>{k.mesaj ?? k.aciklama}</div>
              {k.mesaj && <div className="soluk kucuk-yazi">{k.aciklama}</div>}
            </div>
            {renk && <Rozet renk={renk}>{SONUC[k.sonuc][0]}</Rozet>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Bilgiler({ veri }: { veri: IncelemeVerisi }) {
  const satirlar = [...veri.ek3.ogrenci_bilgileri, ...veri.ek3.isletme_bilgileri];
  return (
    <section className="kart tablo" aria-labelledby="ek3-baslik">
      <h2 id="ek3-baslik">EK-3 bilgileri</h2>
      <table className="ek3">
        <tbody>
          {satirlar.map((h) => (
            <tr key={h.sutun} className={h.sari ? "sari" : undefined}>
              <th scope="row">{h.baslik}</th>
              <td className="deger">
                {h.deger ? okunur(h.alan, h.deger) : <span className="soluk">{h.sari ? "Okunamadı" : "Boş"}</span>}
                {h.duzeltildi && (
                  <span className="duzeltildi-not">Formdan okunan: {h.okunan ? okunur(h.alan, h.okunan) : "boş"}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const RAPOR_RENGI: Record<DenetimMaddesi["karar"], Renk> = {
  "doğru": "tamam", "yanlış": "hata", "hocaya kaldı": "uyari", "değerlendirilemedi": "sade",
};

/** Hocanın EK-1 denetim kurallarındaki maddelere göre sistemin kararı ve gerekçesi. */
function DenetimRaporu({ rapor }: { rapor: DenetimMaddesi[] }) {
  const sayilar = (["doğru", "yanlış", "hocaya kaldı"] as const)
    .map((k) => `${rapor.filter((r) => r.karar === k).length} ${k}`).join(", ");
  return (
    <section className="kart" aria-labelledby="rapor-baslik">
      <details>
        <summary><h2 id="rapor-baslik" className="satir-ici">Denetim raporu ({sayilar})</h2></summary>
        <p className="ipucu">EK-1 denetim kurallarının madde numaralarıyla. Sistem karar veremediyse "hocaya kaldı" yazar.</p>
        <ul className="maddeler">
          {rapor.map((r) => (
            <li key={r.no}>
              <span className="madde-no">{r.no}.</span>
              <div>
                <div>{r.baslik} <span className="soluk kucuk-yazi">({r.yontem})</span></div>
                <div className="soluk kucuk-yazi">{r.gerekce}</div>
              </div>
              <Rozet renk={RAPOR_RENGI[r.karar]}>{r.karar.charAt(0).toLocaleUpperCase("tr") + r.karar.slice(1)}</Rozet>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

function Bildirimler({ veri }: { veri: IncelemeVerisi }) {
  return (
    <section className="kart" aria-labelledby="bildirim-baslik">
      <h2 id="bildirim-baslik">Giden bildirimler</h2>
      {veri.bildirimler.length === 0 ? (
        <p className="soluk">Bu başvuru için öğrenciye henüz mesaj gitmedi.</p>
      ) : (
        <ol className="gecmis">
          {veri.bildirimler.map((b) => (
            <li key={b.id}>
              <div className="soluk kucuk-yazi">
                {gunSaat(b.gonderim ?? b.olusturma)} · {b.kanal_metni}{b.yedek && ` (${b.yedek})`}
              </div>
              <div className="bildirim-basi">
                <b>{b.tur_metni}</b>
                {b.durum !== "gonderildi" && <Rozet renk={b.durum === "hata" ? "hata" : "sade"}>{b.durum_metni}</Rozet>}
              </div>
              <details>
                <summary className="kucuk-yazi">{b.konu}</summary>
                <p className="duz-metin kucuk-yazi">{b.metin}</p>
              </details>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function Gecmis({ veri }: { veri: IncelemeVerisi }) {
  return (
    <section className="kart" aria-labelledby="gecmis-baslik">
      <h2 id="gecmis-baslik">Durum geçmişi</h2>
      <ol className="gecmis">
        {veri.gecmis.map((g, i) => (
          <li key={i}>
            <div className="soluk kucuk-yazi">{gunSaat(g.zaman)} · {g.kim}{g.rol ? ` (${g.rol})` : ""}</div>
            <div>{g.islem === "durum" ? <>{g.eski ? `${g.eski} → ` : ""}<b>{g.yeni}</b></> : <b>İzin cevabı</b>}</div>
            {g.neden && <div className="soluk">{g.neden}</div>}
          </li>
        ))}
      </ol>
    </section>
  );
}

export function Inceleme({ id }: { id: number }) {
  const [veri, setVeri] = useState<IncelemeVerisi | null>(null);
  const [hata, setHata] = useState("");

  const yukle = useCallback(async () => {
    try {
      setVeri(await basvuruIncele(id));
      setHata("");
    } catch (e) {
      setHata((e as Error).message);
    }
  }, [id]);

  useEffect(() => { void yukle(); }, [yukle]);

  if (hata) {
    return (
      <>
        <Bag href={ADRESLER.hocaBasvurular}>Başvurulara dön</Bag>
        <Kutu renk="hata" baslik="Başvuru açılamadı">{hata}</Kutu>
      </>
    );
  }
  if (!veri) return <Yukleniyor />;

  const dikkat = veri.kontroller.filter((k) => k.sonuc === "hocaya_duser" && k.dikkat);
  const rutin = veri.kontroller.filter((k) => k.sonuc === "hocaya_duser" && !k.dikkat);
  const ogrencide = veri.kontroller.filter((k) => k.sonuc === "ogrenci_duzeltmeli" || k.sonuc === "durur");
  const ucret = veri.ek3.ucretli ? "ücretli" : "ücretsiz";

  return (
    <>
      <div className="sayfa-basi genis-bas">
        <Bag href={ADRESLER.hocaBasvurular}>Başvurulara dön</Bag>
        <h1>{veri.ogrenci.ad_soyad ?? "Öğrenci"}</h1>
        <p>
          {veri.ogrenci.ogrenci_no}, {veri.kacinci_staj}. {veri.staj_turu === "yaz" ? "yaz" : "dönem içi"} stajı, {ucret}.
          {" "}{gunAy(veri.baslangic)} – {tamTarih(veri.bitis)}.
          {veri.gonderim_zamani && ` ${gunSaat(veri.gonderim_zamani)} tarihinde gönderdi.`}
          {" "}SGK listesi son günü: {tamTarih(veri.sgk_son_gun)}.
        </p>
        {veri.baslangic_sebebi && (
          <p><strong>Pazartesi dışı başlangıç sebebi:</strong> “{veri.baslangic_sebebi}”</p>
        )}
        <div><Rozet renk={DURUM_RENGI[veri.durum] ?? "sade"}>{veri.durum_metni}</Rozet></div>
      </div>

      <div className="inceleme">
        <div className="inceleme-belge">
          <Belge tur="EK-1" veri={veri} />
          <Belge tur="EK-2" veri={veri} />
        </div>
        <div className="inceleme-bilgi">
          <Duzeltilenler veri={veri} />
          <Maddeler baslik="Dikkat isteyenler" kontroller={dikkat} renk="uyari"
            aciklama="Bu başvuruya özgü; kararı sen verirsin." />
          <Maddeler baslik="Rutin bakılacaklar" kontroller={rutin}
            aciklama="Her başvuruda bakılan maddeler." />
          <Maddeler baslik="Öğrencide kalan sorunlar" kontroller={ogrencide} renk="hata" />
          <GecBasvuru veri={veri} degisti={setVeri} />
          <KararBolumu veri={veri} degisti={setVeri} />
          <Bilgiler veri={veri} />
          <section className="kart" aria-labelledby="kontrol-baslik">
            <details>
              <summary><h2 id="kontrol-baslik" className="satir-ici">Bütün kontroller ({veri.kontroller.length})</h2></summary>
              <ul className="maddeler">
                {veri.kontroller.map((k) => (
                  <li key={k.no}>
                    <span className="madde-no">{k.no}.</span>
                    <div>
                      <div>{k.aciklama}</div>
                      {k.mesaj && <div className="soluk kucuk-yazi">{k.mesaj}</div>}
                    </div>
                    <Rozet renk={SONUC[k.sonuc][1]}>{SONUC[k.sonuc][0]}</Rozet>
                  </li>
                ))}
              </ul>
            </details>
          </section>
          <DenetimRaporu rapor={veri.denetim_raporu} />
          <Bildirimler veri={veri} />
          <Gecmis veri={veri} />
        </div>
      </div>
    </>
  );
}
