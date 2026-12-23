// Staj komisyonunun iletişim bilgileri. Değerler bilgiler.ts'ten gelir.
import { ILETISIM } from "../bilgiler";
import { SayfaBasi } from "../ortak";

export function BizeUlasin() {
  return (
    <>
      <SayfaBasi baslik="Bize ulaşın">Staj komisyonuna e-postayla yazabilir ya da odamıza gelebilirsiniz.</SayfaBasi>
      <div className="kart">
        <dl className="ozet">
          <div>
            <dt>Komisyon e-postası</dt>
            <dd><a href={`mailto:${ILETISIM.eposta}`}>{ILETISIM.eposta}</a></dd>
          </div>
          <div>
            <dt>Oda</dt>
            <dd>{ILETISIM.oda}</dd>
          </div>
        </dl>
      </div>
    </>
  );
}
