/** Blob yüklemesi neden düştü? true: ağa hiç ulaşılamadı (tarayıcı çevrimdışı ya da istek gitmedi; fetch ve
 *  @vercel/blob bu durumda TypeError fırlatır). false: sunucu ya da depo cevap verip reddetti (jeton
 *  alınamadı, Blob hata döndü); o zaman "bağlantınızı denetleyin" demek yanıltır. */
export function blobHatasiAgdanMi(
  hata: unknown,
  cevrimici: boolean = typeof navigator === "undefined" || navigator.onLine,
): boolean {
  if (!cevrimici) return true;
  return hata instanceof TypeError || (hata as { name?: unknown } | null)?.name === "TypeError";
}
