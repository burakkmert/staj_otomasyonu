// Service worker: telefonda ana ekrana eklenen uygulamanın arka plan işçisi.
// - Bildirim (web push): sunucunun gönderdiği kısa mesajı gösterir; tıklanınca ilgili sayfayı açar.
//   Mesajda yalnızca konu ve sayfa adresi bulunur; belge içeriği ve kişisel bilgi gelmez.
// - Önbellek: yalnızca uygulamanın kabuğu (ana sayfa) çevrimdışıyken açılsın diye saklanır;
//   /api istekleri hiçbir zaman önbelleğe alınmaz.
// - Güncelleme: derleme sırasında "__SURUM__" yerine sürüm yazılır (vite.config.ts). Böylece her yayında bu
//   dosya değişir; tarayıcı yeni işçiyi kurar, eski önbellekler silinir ve açık sayfalara haber gider.
const SURUM = "__SURUM__";
const KABUK = `staj-kabuk-${SURUM}`;

self.addEventListener("install", (olay) => {
  // "reload": kabuk tarayıcının HTTP önbelleğinden değil sunucudan alınır
  olay.waitUntil(
    caches.open(KABUK).then((c) => c.add(new Request("/", { cache: "reload" }))).catch(() => undefined),
  );
  self.skipWaiting();
});

self.addEventListener("activate", (olay) => {
  olay.waitUntil(
    caches.keys()
      .then((adlar) => Promise.all(adlar.filter((a) => a !== KABUK).map((a) => caches.delete(a))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (olay) => {
  const istek = olay.request;
  if (istek.method !== "GET" || new URL(istek.url).origin !== self.location.origin) return;
  if (new URL(istek.url).pathname.startsWith("/api/")) return;
  // Sayfa gezintisi: önce ağ (HTML her seferinde sunucuda doğrulanır); ağ yoksa saklanan kabuk
  if (istek.mode === "navigate") {
    olay.respondWith(
      fetch(istek.url, { cache: "no-cache", credentials: "same-origin" })
        .catch(() => caches.match("/").then((y) => y || Response.error())),
    );
  }
});

// Açık sayfa, devreye giren işçinin kendisiyle aynı sürümde olup olmadığını sorar (src/surum.ts).
self.addEventListener("message", (olay) => {
  if (olay.data === "surum" && olay.ports[0]) olay.ports[0].postMessage(SURUM);
});

self.addEventListener("push", (olay) => {
  let veri = {};
  try {
    veri = olay.data ? olay.data.json() : {};
  } catch {
    veri = { baslik: olay.data ? olay.data.text() : "" };
  }
  const baslik = veri.baslik || "Staj Yönetim Sistemi";
  olay.waitUntil(self.registration.showNotification(baslik, {
    body: veri.metin || "Ayrıntılar için sisteme giriş yapın.",
    icon: "/simge-192.png",
    badge: "/simge-192.png",
    tag: veri.etiket || undefined,
    data: { adres: veri.adres || "/" },
  }));
});

self.addEventListener("notificationclick", (olay) => {
  olay.notification.close();
  const adres = new URL((olay.notification.data && olay.notification.data.adres) || "/", self.location.origin).href;
  olay.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((pencereler) => {
      for (const p of pencereler) {
        if (p.url === adres && "focus" in p) return p.focus();
      }
      return self.clients.openWindow(adres);
    }),
  );
});
