// Düğme: birincil (ana iş), ikincil (yan iş), sessiz (yazı gibi), tehlike (geri alınamaz iş).
// Yükleniyorken dönen simge görünür, düğme basılamaz ve ekran okuyucuya "meşgul" denir.
// DugmeBag aynı görünüşte sayfa içi bağlantıdır (adres değiştirir, yeni sekmede de açılır).
import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ReactNode } from "react";
import { Bag } from "../yonlendirme";
import { Simge, type SimgeAdi } from "./Simge";

export type DugmeTuru = "birincil" | "ikincil" | "sessiz" | "tehlike";
type Boyut = "kucuk" | "normal" | "buyuk";

const SINIF: Record<DugmeTuru, string> = { birincil: "dugme", ikincil: "ikincil", sessiz: "sessiz", tehlike: "tehlike" };

export function dugmeSinifi(tur: DugmeTuru = "birincil", boyut: Boyut = "normal", ek?: string) {
  return [SINIF[tur], boyut === "normal" ? "" : boyut, ek ?? ""].filter(Boolean).join(" ");
}

type Ortak = { tur?: DugmeTuru; boyut?: Boyut; simge?: SimgeAdi; sagSimge?: SimgeAdi; children: ReactNode };

export function Dugme({ tur, boyut, simge, sagSimge, yukleniyor = false, className, children, disabled, ...kalan }:
  Ortak & { yukleniyor?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      {...kalan}
      className={dugmeSinifi(tur, boyut, className)}
      disabled={disabled || yukleniyor}
      aria-busy={yukleniyor || undefined}
    >
      {/* key: dönen çizim yerinde değiştirilmez, yeni simge sıfırdan çizilir */}
      {yukleniyor ? <Simge key="donen" ad="donen" className="donuyor" /> : simge && <Simge key={simge} ad={simge} />}
      {children}
      {sagSimge && !yukleniyor && <Simge ad={sagSimge} />}
    </button>
  );
}

export function DugmeBag({ tur, boyut, simge, sagSimge, className, children, href, ...kalan }:
  Ortak & AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  return (
    <Bag href={href} {...kalan} className={dugmeSinifi(tur, boyut, className)}>
      {simge && <Simge ad={simge} />}
      {children}
      {sagSimge && <Simge ad={sagSimge} />}
    </Bag>
  );
}
