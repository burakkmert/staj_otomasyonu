// Staj komisyonunun ve ilgili birimlerin iletişim bilgileri. Değerler bilgiler.ts'ten gelir.
// E-postalar mailto:, telefon tel: bağlantısıdır; her satırda adresin ne için kullanılacağı yazar.
import { ADRES, ILETISIM_EPOSTALARI, KOMISYON, TELEFON } from "../bilgiler";
import { Kart } from "../bilesenler/Kart";
import { Uyari } from "../bilesenler/Uyari";
import { SayfaBasi } from "../ortak";

export function BizeUlasin() {
  return (
    <>
      <SayfaBasi baslik="Bize ulaşın">
        Staj işlemlerinizle ilgili sorularınızı aşağıdaki kanallardan iletebilirsiniz. Lütfen konunuza uygun
        adresi seçiniz.
      </SayfaBasi>

      <Kart baslik="Staj komisyonu">
        <dl className="ozet">
          <div>
            <dt>Komisyon üyeleri</dt>
            {KOMISYON.uyeler.map((ad) => <dd key={ad}>{ad}</dd>)}
          </div>
        </dl>
        <Uyari tur="bilgi" sessiz>{KOMISYON.not}</Uyari>
      </Kart>

      <Kart baslik="E-posta adresleri">
        <dl className="ozet">
          {ILETISIM_EPOSTALARI.map((e) => (
            <div key={e.adres}>
              <dt>{e.amac}</dt>
              <dd>
                <a className="bolunmez" href={`mailto:${e.adres}`}>{e.adres}</a>
                <span className="ozet-aciklama kucuk-yazi soluk">{e.aciklama}</span>
              </dd>
            </div>
          ))}
        </dl>
      </Kart>

      <Kart baslik="Telefon ve adres">
        <dl className="ozet">
          <div>
            <dt>Telefon</dt>
            <dd><a className="bolunmez" href={`tel:${TELEFON.arama}`}>{TELEFON.gorunen}</a></dd>
          </div>
          <div>
            <dt>Adres</dt>
            <dd>{ADRES}</dd>
          </div>
        </dl>
      </Kart>
    </>
  );
}
