/* PrixBug : notifications sur l'appareil. Aucune donnée envoyée : les réglages restent ici. */
const STORE="pb-notif",P="/__prefs",S="/__seen";
const get=k=>caches.open(STORE).then(c=>c.match(k)).then(r=>r?r.json():null).catch(()=>null);
const put=(k,v)=>caches.open(STORE).then(c=>c.put(k,new Response(JSON.stringify(v))));
self.addEventListener("install",()=>self.skipWaiting());
self.addEventListener("activate",e=>e.waitUntil(self.clients.claim()));
self.addEventListener("message",e=>{if(e.data&&"prefs"in e.data)e.waitUntil(put(P,e.data.prefs))});
const drop=d=>d.p0>0&&d.p1!=null?Math.round((1-d.p1/d.p0)*100):null;
const eur=n=>Number(n).toLocaleString("fr-FR",{style:"currency",currency:"EUR"});
function match(p,d){if(d.locked||d.exp||!d.t)return false;const dr=drop(d);if(dr==null||dr<(p.min||70))return false;
 if(p.cats&&p.cats.length&&!p.cats.includes(d.c))return false;
 if(p.brands&&p.brands.length){const h=" "+d.t.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ")+" ";return p.brands.some(b=>h.includes(" "+b.replace(/-/g," ")+" "))}return true}
async function check(){
 const p=await get(P);if(!p)return;
 const j=await fetch("deals.json",{cache:"no-store"}).then(r=>r.json()).catch(()=>null);if(!j||!Array.isArray(j.deals))return;
 const seen=await get(S),ids=j.deals.map(d=>d.id);await put(S,ids.slice(0,400));
 if(!seen)return; /* premier passage : on mémorise sans notifier */
 const old=new Set(seen),open=(await self.clients.matchAll({type:"window"})).some(c=>c.visibilityState==="visible");if(open)return;
 for(const d of j.deals.filter(d=>!old.has(d.id)&&match(p,d)).slice(0,3))
  await self.registration.showNotification("Erreur de prix −"+drop(d)+" %",{body:d.t+" à "+eur(d.p1)+(d.m?" chez "+d.m:""),icon:"icon-192.png",badge:"icon-192.png",tag:d.id,data:{url:typeof d.pg==="string"?d.pg:"./#d-"+d.id}});
}
self.addEventListener("periodicsync",e=>{if(e.tag==="deals")e.waitUntil(check())});
self.addEventListener("notificationclick",e=>{e.notification.close();const u=new URL((e.notification.data&&e.notification.data.url)||"./",self.registration.scope).href;
 e.waitUntil(self.clients.matchAll({type:"window"}).then(cs=>{for(const c of cs)if("focus"in c){c.navigate(u);return c.focus()}return self.clients.openWindow(u)}))});
