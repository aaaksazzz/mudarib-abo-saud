const VERSION="stp-pwa-v3";
const STATIC_CACHE=VERSION+"-static";
const PAGE_CACHE=VERSION+"-pages";
const STATIC_ASSETS=["/static/app.css","/static/app.js","/static/manifest.webmanifest","/static/icon.svg","/static/offline.html"];
const PRIVATE_PATHS=["/login","/register","/admin"];
self.addEventListener("install",event=>{event.waitUntil(caches.open(STATIC_CACHE).then(cache=>cache.addAll(STATIC_ASSETS)).then(()=>self.skipWaiting()))});
self.addEventListener("activate",event=>{event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>!key.startsWith(VERSION)).map(key=>caches.delete(key)))).then(()=>self.clients.claim()))});
self.addEventListener("fetch",event=>{
 const request=event.request,url=new URL(request.url);
 if(request.method!=="GET"||url.origin!==self.location.origin||url.pathname.startsWith("/api/"))return;
 if(request.mode==="navigate"){
  if(PRIVATE_PATHS.includes(url.pathname)){
   event.respondWith(fetch(request,{cache:"no-store"}));
   return;
  }
  event.respondWith(fetch(request,{cache:"no-store"}).then(response=>{
   if(response.ok&&(url.pathname==="/"||url.pathname.startsWith("/market/"))){const copy=response.clone();caches.open(PAGE_CACHE).then(cache=>cache.put(request,copy))}
   return response;
  }).catch(()=>caches.match(request).then(hit=>hit||caches.match("/static/offline.html"))));
  return;
 }
 if(url.pathname.startsWith("/static/")){
  event.respondWith(caches.match(request).then(hit=>hit||fetch(request).then(response=>{if(response.ok){const copy=response.clone();caches.open(STATIC_CACHE).then(cache=>cache.put(request,copy))}return response})));
 }
});
