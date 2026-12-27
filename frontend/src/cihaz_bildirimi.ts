// Bu cihazda bildirim (web push). Tarayıcı izin verirse service worker (public/sw.js) kaydedilir,
// tarayıcının bildirim servisine abone olunur ve abonelik sunucuya gönderilir. Sunucunun genel
// anahtarı yoksa (.env'de VAPID anahtarları boş) bu özellik kapalıdır.
import { pushAboneligiKaldir, pushAboneOl } from "./api";

export const destekleniyor = () =>
  typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

/** Service worker'ı kaydeder (ana ekrana ekleme ve bildirim için). Hata sessizce yutulur. */
export async function isciyiKaydet(): Promise<ServiceWorkerRegistration | null> {
  if (!("serviceWorker" in navigator)) return null;
  try {
    // updateViaCache "none": yeni sürüm aranırken sw.js HTTP önbelleğinden okunmaz
    return await navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" });
  } catch {
    return null;
  }
}

function anahtarCoz(b64: string): Uint8Array<ArrayBuffer> {
  const dolgu = "=".repeat((4 - (b64.length % 4)) % 4);
  const ham = atob((b64 + dolgu).replace(/-/g, "+").replace(/_/g, "/"));
  const dizi = new Uint8Array(new ArrayBuffer(ham.length));
  for (let i = 0; i < ham.length; i++) dizi[i] = ham.charCodeAt(i);
  return dizi;
}

/** Bu cihazın mevcut aboneliği (yoksa null). */
export async function mevcutAbonelik(): Promise<PushSubscription | null> {
  if (!destekleniyor()) return null;
  const kayit = await navigator.serviceWorker.getRegistration("/");
  return kayit ? kayit.pushManager.getSubscription() : null;
}

export class IzinVerilmedi extends Error {}

/** İzin ister, abone olur ve aboneliği sunucuya kaydeder. */
export async function bildirimiAc(genelAnahtar: string): Promise<void> {
  const izin = await Notification.requestPermission();
  if (izin !== "granted") {
    throw new IzinVerilmedi("Bildirim izni verilmedi. Tarayıcının site ayarlarından izin verebilirsiniz.");
  }
  const kayit = (await isciyiKaydet()) ?? (await navigator.serviceWorker.ready);
  await navigator.serviceWorker.ready;
  const abonelik = (await kayit.pushManager.getSubscription())
    ?? (await kayit.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: anahtarCoz(genelAnahtar) }));
  const json = abonelik.toJSON();
  await pushAboneOl({ endpoint: abonelik.endpoint, p256dh: json.keys?.p256dh ?? "", auth: json.keys?.auth ?? "" });
}

/** Bu cihazın aboneliğini kaldırır (sunucudan ve tarayıcıdan). */
export async function bildirimiKapat(): Promise<void> {
  const abonelik = await mevcutAbonelik();
  if (!abonelik) return;
  await pushAboneligiKaldir(abonelik.endpoint);
  await abonelik.unsubscribe();
}
