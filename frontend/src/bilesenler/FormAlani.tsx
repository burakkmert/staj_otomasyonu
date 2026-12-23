// Form alanı: etiket, isteğe bağlı yardım metni ve satır içi hata. Girdinin kendisi çocuk olarak verilir;
// kimlik ve "aria-describedby" bağları buradan gelir, böylece ekran okuyucu yardımı ve hatayı okur.
import { useId, type ReactNode } from "react";
import { Simge } from "./Simge";

export type GirdiBaglari = { id: string; "aria-describedby"?: string; "aria-invalid"?: true };

export function FormAlani({ etiket, yardim, hata, istegeBagli, genis, className, children }: {
  etiket: ReactNode; yardim?: ReactNode; hata?: ReactNode; istegeBagli?: boolean; genis?: boolean; className?: string;
  children: (baglar: GirdiBaglari) => ReactNode;
}) {
  const id = useId();
  const yardimId = `${id}-yardim`;
  const hataId = `${id}-hata`;
  const tarif = [yardim ? yardimId : "", hata ? hataId : ""].filter(Boolean).join(" ") || undefined;
  const sinif = ["form-alani", genis ? "genis" : "", hata ? "hatali" : "", className ?? ""].filter(Boolean).join(" ");
  return (
    <div className={sinif}>
      <label htmlFor={id}>
        {etiket}
        {istegeBagli && <span className="istege"> (boş bırakılabilir)</span>}
      </label>
      {children({ id, "aria-describedby": tarif, "aria-invalid": hata ? true : undefined })}
      {yardim && <span id={yardimId} className="ipucu">{yardim}</span>}
      {hata && (
        <span id={hataId} className="hata-yazi">
          <Simge ad="hata" boyut={16} />
          <span>{hata}</span>
        </span>
      )}
    </div>
  );
}
