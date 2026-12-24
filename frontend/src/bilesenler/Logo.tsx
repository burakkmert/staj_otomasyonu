// Balıkesir Üniversitesi logosu. Koyu turkuaz zeminde de okunsun diye beyaz, yuvarlak bir zeminin içinde durur;
// boyutu çağıran yerin sınıfından (.logo-daire) gelir, logo oranı bozulmadan sığdırılır.
export function Logo({ className }: { className?: string }) {
  return (
    <span className={["logo-daire", className ?? ""].filter(Boolean).join(" ")}>
      <img src="/baun-logo-128.png" alt="Balıkesir Üniversitesi logosu" width={128} height={128} decoding="async" />
    </span>
  );
}
