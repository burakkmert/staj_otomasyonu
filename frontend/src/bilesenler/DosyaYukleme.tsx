// Dosya yükleme alanı: sürükle-bırak ya da "Dosya seçin". Seçilen dosyanın adı, boyutu ve (resimse)
// küçük önizlemesi görünür; yükleme sürerken ilerleme çubuğu dolar. Asıl girdi gerçek bir <input type=file>'dır,
// klavyeyle ve ekran okuyucuyla da kullanılır.
import { useEffect, useId, useRef, useState, type DragEvent } from "react";
import { Simge } from "./Simge";

const KABUL = "application/pdf,image/jpeg,image/png";

function boyutYazisi(bayt: number) {
  if (bayt < 1024 * 1024) return `${Math.max(1, Math.round(bayt / 1024))} KB`;
  return `${(bayt / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
}

export function DosyaYukleme({ etiket, aciklama, ilerleme, mesgul, devreDisi, kucuk, kabul = KABUL, onSec }: {
  /** Girdinin erişilebilir adı (ör. "EK-1 dosyası seç") */
  etiket: string;
  aciklama?: string;
  /** 0-1 arası; yükleme sürüyorsa verilir */
  ilerleme?: number | null;
  mesgul?: boolean;
  devreDisi?: boolean;
  /** Belge zaten varken "yeniden yükle" için sade, tek satırlık görünüm */
  kucuk?: boolean;
  /** Kabul edilen dosya türleri (varsayılan: PDF, JPEG, PNG) */
  kabul?: string;
  onSec: (dosya: File) => void;
}) {
  const id = useId();
  const girdi = useRef<HTMLInputElement>(null);
  const [ustunde, setUstunde] = useState(false);
  const [secilen, setSecilen] = useState<File | null>(null);
  const [onizleme, setOnizleme] = useState<string | null>(null);

  useEffect(() => {
    if (!secilen || !secilen.type.startsWith("image/")) { setOnizleme(null); return; }
    const adres = URL.createObjectURL(secilen);
    setOnizleme(adres);
    return () => URL.revokeObjectURL(adres);
  }, [secilen]);

  function sec(dosya: File | undefined) {
    if (!dosya || devreDisi || mesgul) return;
    setSecilen(dosya);
    onSec(dosya);
  }

  function birak(e: DragEvent) {
    e.preventDefault();
    setUstunde(false);
    sec(e.dataTransfer.files?.[0]);
  }

  const yuzde = ilerleme != null ? Math.round(ilerleme * 100) : null;

  return (
    <div
      className={`dosya-yukleme${kucuk ? " kucuk" : ""}${ustunde ? " ustunde" : ""}${devreDisi ? " kapali" : ""}`}
      onDragOver={(e) => { e.preventDefault(); if (!devreDisi) setUstunde(true); }}
      onDragLeave={() => setUstunde(false)}
      onDrop={birak}
    >
      <input
        ref={girdi} id={id} type="file" accept={kabul} className="gorunmez-girdi" aria-label={etiket}
        disabled={devreDisi || mesgul}
        onChange={(e) => { sec(e.target.files?.[0]); e.target.value = ""; }}
      />
      {!kucuk && <span className="yukleme-simge" aria-hidden="true"><Simge ad="yukle" boyut={26} /></span>}
      <div className="yukleme-yazi">
        {!kucuk && <p className="yukleme-baslik">Dosyayı buraya sürükleyin ya da seçin</p>}
        {aciklama && <p className="ipucu">{aciklama}</p>}
      </div>
      <label htmlFor={id} className={`dugme ${kucuk ? "ikincil kucuk" : "ikincil"}${devreDisi || mesgul ? " kapali" : ""}`} aria-hidden="true">
        <Simge ad={kucuk ? "donen" : "belge"} boyut={18} />
        {kucuk ? "Yeni belge yükle" : "Dosya seçin"}
      </label>
      {secilen && (mesgul || yuzde != null) && (
        <div className="yukleme-dosya">
          {onizleme ? <img src={onizleme} alt="" className="yukleme-onizleme" /> : <span className="pdf-karo" aria-hidden="true">{(secilen.name.split(".").pop() ?? "").toUpperCase().slice(0, 4) || "PDF"}</span>}
          <div className="yukleme-dosya-yazi">
            <b>{secilen.name}</b>
            <span className="ipucu">{boyutYazisi(secilen.size)}{yuzde != null && ` · %${yuzde}`}</span>
            <div className="ilerleme" role="progressbar" aria-label="Yükleme" aria-valuemin={0} aria-valuemax={100} aria-valuenow={yuzde ?? undefined}>
              <span style={{ width: `${yuzde ?? 100}%` }} className={yuzde == null ? "belirsiz" : undefined} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
