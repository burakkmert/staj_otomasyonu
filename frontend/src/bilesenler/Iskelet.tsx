// Yükleniyor iskeleti: sayfanın kabaca şeklini gri çizgilerle gösterir. Ekran okuyucuya yalnızca
// "Yükleniyor" denir. "Hareketi azalt" açıksa parıltı durur.
export function Iskelet({ satir = 3, baslik = true, yazi = "Yükleniyor…" }: { satir?: number; baslik?: boolean; yazi?: string }) {
  return (
    <div className="kart iskelet-kart" role="status" aria-live="polite">
      <span className="gorunmez">{yazi}</span>
      {baslik && <span className="iskelet iskelet-baslik" aria-hidden="true" />}
      {Array.from({ length: satir }, (_, i) => (
        <span key={i} className="iskelet iskelet-satir" style={{ width: `${92 - i * 14}%` }} aria-hidden="true" />
      ))}
    </div>
  );
}

/** Sayfa açılırken: başlık ve iki kart */
export function SayfaIskeleti() {
  return (
    <div className="dikey-genis">
      <div className="iskelet-bas" aria-hidden="true">
        <span className="iskelet iskelet-h1" />
        <span className="iskelet iskelet-satir" style={{ width: "40%" }} />
      </div>
      <Iskelet satir={3} />
      <Iskelet satir={2} baslik={false} yazi="" />
    </div>
  );
}
