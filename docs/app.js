/* PrixBug : fil des erreurs, alertes sur mesure, partage. */
{
const CATS={"High-tech":"M30 34h40v26H30zM44 66h12","Maison":"M28 50 50 32l22 18M34 46v22h32V46","Électroménager":"M36 30h28v40H36zM36 44h28M44 37h2","Mode":"M38 32l-10 8 6 8 4-3v25h24V45l4 3 6-8-10-8c-2 5-6 7-12 7s-10-2-12-7z","Beauté":"M44 30h12v10H44zM40 40h20v30H40z","Sport":"M50 30a20 20 0 1 0 .1 0M30 50h40M50 30v40","Jeux vidéo":"M30 42h40v18H30zM38 47v8M34 51h8M58 49h.1M63 53h.1","Jouets":"M50 30l6 12 13 2-9 9 2 13-12-6-12 6 2-13-9-9 13-2z","Voyage":"M30 56l40-16-6 18-10-6-6 10-2-12z","Autre":"M32 42l14-12h22v22L54 66 32 44zM60 38h.1"};
const $=s=>document.querySelector(s);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const https=u=>typeof u==="string"&&/^https:\/\//.test(u)?u:"";
const eur=n=>Number(n).toLocaleString("fr-FR",{style:"currency",currency:"EUR"});
const dropOf=d=>d.locked?(Number.isFinite(d.drop)?d.drop:null):(d.p0>0&&d.p1!=null?Math.round((1-d.p1/d.p0)*100):null);
const ago=t=>{const m=(Date.now()-t)/6e4;if(m<60)return"il y a "+Math.max(1,Math.round(m))+" min";const h=m/60;if(h<48)return"il y a "+Math.round(h)+" h";return"il y a "+Math.round(h/24)+" j"};
const icon=c=>`<svg class="gem" viewBox="0 0 100 100" aria-hidden="true"><use href="#gem"/><path d="${CATS[c]||CATS.Autre}" fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" opacity=".95"/></svg>`;
let deals=[],status="live",loaded=false,life=null,saved=null,known=null;const fresh=new Map();
$("#cat").innerHTML='<option value="">Toutes</option>'+Object.keys(CATS).map(c=>`<option>${c}</option>`).join("");
try{const s=JSON.parse(localStorage.getItem("pb2")||"{}");for(const k of["cat","min","sort"])if(s[k]!=null)$("#"+k).value=s[k];if(s.status)status=s.status}catch(e){}
const setToggle=()=>document.querySelectorAll("#fil .toggle button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.s===status));
setToggle();

function relBox(d,ex){
 if(ex||!Number.isFinite(d.rel))return"";const v=Math.max(0,Math.min(100,Math.round(d.rel)));
 return `<a class="rel" href="#fiabilite" title="Voir la méthode de calcul"><span>Fiabilité estimée</span><b>${v} %</b><i style="--v:${v}%"></i><small>${(d.rel_n||0)<5?"Provisoire : peu d'historique chez ce marchand":"D'après "+esc(d.rel_n)+" erreurs observées chez ce marchand"}</small></a>`;
}
function clock(d){
 if(!life||!(life.med_min>0))return"";
 const age=(Date.now()-(d.at||0))/6e4,left=Math.round(life.med_min-age),tag=life.demo?" (exemple)":"";
 const base=`durée de vie médiane observée : ${esc(life.med_min)} min, sur ${esc(life.n)} erreurs${tag}`;
 return left>0?`<p class="clock">Encore <b>environ ${left} min</b> avant correction estimée · ${base}<i style="--r:${Math.max(3,Math.min(100,left/life.med_min*100)).toFixed(0)}%"></i></p>`
  :`<p class="clock"><b>Peut disparaître à tout moment</b> · ${base}<i style="--r:3%"></i></p>`;
}
const pg=d=>typeof d.pg==="string"&&/^erreur\/[a-z0-9-]+\.html$/.test(d.pg)?d.pg:"";
const plural=(n,w)=>n+" "+w+(n>1?"s":"");
function proof(d){const ok=Math.max(0,d.ok|0),ko=Math.max(0,d.ko|0);if(!ok&&!ko)return"";
 return `<p class="proof"><b>${plural(ok,"membre")}</b> ${ok>1?"ont":"a"} reçu ${ok>1?"leur":"sa"} commande${ko?` · ${plural(ko,"annulation")}`:""}</p>`}
const SHI='<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12v7a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-7M16 6l-4-4-4 4M12 2v13"/></svg>';
function card(d){
 const dr=dropOf(d),ex=!!d.exp;
 const shard=dr!=null?`<span class="shard">−${esc(dr)} %</span>`:"";
 if(d.locked)return `<article class="glass card"><div class="pic">${icon(d.c)}${shard}<div class="tags"><span class="pill lock">Réservée aux abonnés</span></div></div><div class="body"><div class="meta"><span>${esc(d.c||"")}</span><span>·</span><span>${ago(d.at)}</span></div><h3>Erreur de prix vérifiée</h3><p class="note">Envoyée aux abonnés Premium. Elle apparaîtra ici 24 h plus tard.</p><div class="go"><a class="cta" href="#alertes">La recevoir tout de suite</a></div></div></article>`;
 const img=https(d.img),url=https(d.u),src=https(d.su);
 const st=ex?'<span class="pill off">Expirée</span>':d.demo?'<span class="pill demo">Exemple de présentation</span>':'<span class="pill ok">Vérifiée '+ago(d.checked_at||d.at)+'</span>';
 return `<article class="glass card${ex?" expired":""}${fresh.has(d.id)?" fresh":""}" id="d-${esc(d.id)}">
  <div class="pic">${img?`<img src="${esc(img)}" alt="${esc(d.t)}" width="400" height="300" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-c="${esc(d.c||"")}">`:icon(d.c)}${shard}<div class="tags">${st}</div></div>
  <div class="body">
   <div class="meta"><span>${esc(d.m||"")}</span><span>·</span><span>${esc(d.c||"")}</span><span>·</span><span>${ago(d.at)}</span></div>
   <h3>${esc(d.t)}</h3>
   <div class="price"><span class="now">${eur(d.p1)}</span>${d.p0>0?`<span class="was">${eur(d.p0)}</span>`:""}</div>
   ${relBox(d,ex)}
   ${ex?"":clock(d)}
   ${d.n?`<p class="note">${esc(d.n)}</p>`:""}
   ${proof(d)}
   <div class="go">${url&&!ex?`<a class="cta" href="${esc(url)}" target="_blank" rel="noopener nofollow sponsored">Voir l'offre${d.m?" chez "+esc(d.m):""}</a>`:""}${ex?"":`<button type="button" class="ghost share" data-share="${esc(d.id)}">${SHI}Partager</button>`}${src?`<a class="ghost" href="${esc(src)}" target="_blank" rel="noopener nofollow">Source</a>`:""}${pg(d)?`<a class="ghost" href="${esc(pg(d))}">Fiche</a>`:""}</div>
  </div></article>`;
}
function render(){
 const q=$("#q").value.trim().toLowerCase(),cat=$("#cat").value,min=+$("#min").value,sort=$("#sort").value;
 try{localStorage.setItem("pb2",JSON.stringify({cat,min,sort,status}))}catch(e){}
 const active=deals.filter(d=>!d.exp),today=deals.filter(d=>Date.now()-d.at<864e5);
 const best=active.reduce((m,d)=>Math.max(m,dropOf(d)??0),0);
 $("#stats").hidden=$("#live").hidden=!active.length;
 $("#stats").innerHTML=`<div><b>${active.length}</b><span>erreurs actives</span></div><div><b>${today.length}</b><span>repérées en 24 h</span></div><div><b>${best?"−"+best+" %":"—"}</b><span>plus forte baisse active</span></div><div><b>${deals.filter(d=>d.locked).length}</b><span>réservées aux abonnés</span></div>`;
 let list=deals.filter(d=>(status==="all"||!d.exp)&&(!cat||d.c===cat)&&(min===0||(dropOf(d)??-1)>=min)&&(!q||(!d.locked&&((d.t||"")+" "+(d.m||"")).toLowerCase().includes(q))));
 list.sort(sort==="drop"?(a,b)=>(dropOf(b)??-1)-(dropOf(a)??-1):sort==="price"?(a,b)=>(a.p1??1e9)-(b.p1??1e9):(a,b)=>b.at-a.at);
 list.sort((a,b)=>(a.exp?1:0)-(b.exp?1:0));
 $("#count").textContent=loaded?list.length+" annonce"+(list.length>1?"s":""):"";
 const more=status==="live"&&deals.some(d=>d.exp);
 $("#grid").innerHTML=list.length?list.map(card).join(""):`<div class="glass empty"><svg viewBox="0 0 100 100" aria-hidden="true"><use href="#gem"/></svg><h3 class="disp" style="margin:0 0 6px">${loaded?"Aucune erreur active pour le moment":"Chargement…"}</h3><p class="note">Les vraies erreurs de prix sont rares et disparaissent vite. Activez les alertes pour ne pas rater la prochaine.</p><p style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap"><a class="cta" href="#alertes">Activer les alertes</a>${more?`<button class="ghost" id="showall">Voir les expirées</button>`:""}</p></div>`;
 if(window.pbWatch&&document.documentElement.classList.contains("lw"))pbWatch();
 $("#grid").querySelectorAll("img[data-c]").forEach(im=>im.addEventListener("error",()=>{const t=document.createElement("template");t.innerHTML=icon(im.dataset.c);im.replaceWith(t.content)},{once:true}));
}
for(const id of["#q","#cat","#min","#sort"])$(id).addEventListener("input",render);
$("#qf").addEventListener("submit",e=>{e.preventDefault();render();$("#q").blur();const g=$("#grid"),r=g.getBoundingClientRect();if(r.top<0||r.top>innerHeight*.6)g.scrollIntoView({behavior:matchMedia("(prefers-reduced-motion:reduce)").matches?"auto":"smooth",block:"start"})});
document.querySelectorAll("#fil .toggle button").forEach(b=>b.addEventListener("click",()=>{status=b.dataset.s;setToggle();render()}));
$("#grid").addEventListener("click",e=>{if(e.target.id==="showall"){status="all";setToggle();render()}const b=e.target.closest("[data-share]");if(b)openShare(b.dataset.share,b)});
let bot="";const BNOTE=$("#bnote").textContent;
const CL=Object.keys(CATS);
$("#bcats").innerHTML=CL.map((c,i)=>`<label><input type="checkbox" value="${i}"><span>${c}</span></label>`).join("");
function payload(){
 let mask=0;document.querySelectorAll("#bcats input:checked").forEach(x=>mask|=1<<+x.value);
 const head="p"+mask.toString(36).padStart(2,"0")+$("#bmin").value;
 const brands=$("#bbrands").value.split(",").map(b=>b.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim().replace(/ /g,"-")).filter(Boolean);
 let out=head,used=[];for(const b of brands){const nx=out+(used.length?"_":"")+b;if(nx.length>64)break;out=nx;used.push(b)}
 return {p:out,used,mask};
}
function build(){
 const {p,used,mask}=payload();
 const cats=CL.filter((c,i)=>mask>>i&1);
 $("#bsum").textContent="Vous recevrez : "+(cats.length?cats.join(", "):"toutes les catégories")+(used.length?", marques "+used.map(b=>b.replace(/-/g," ")).join(", "):"")+", à partir de −"+$("#bmin").value+" %.";
 const a=$("#bgo");
 if(bot){a.href="https://t.me/"+bot+"?start="+p;a.target="_blank";a.rel="noopener";a.removeAttribute("aria-disabled");$("#bnote").textContent=BNOTE}
 else{a.href="#mesure";a.setAttribute("aria-disabled","true");$("#bnote").textContent="Le bouton s'activera dès la mise en ligne du bot Telegram. Gratuit : 3 alertes sur mesure par jour. Premium : illimité."}
}
$("#builder").addEventListener("input",build);$("#builder").addEventListener("submit",e=>{e.preventDefault();build();document.activeElement&&document.activeElement.blur();setTimeout(()=>$("#bgo").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion:reduce)").matches?"auto":"smooth",block:"center"}),250)});
$("#bgo").addEventListener("click",e=>{if(!bot)e.preventDefault()});
setTimeout(build,0);
render();
function load(){return fetch("deals.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw 0;return r.json()}).then(j=>{
 loaded=true;deals=(Array.isArray(j.deals)?j.deals:[]).filter(d=>d&&(d.locked||(d.t&&d.p1!=null))&&Number.isFinite(d.at));
 const ids=deals.map(d=>d.id);
 if(known){const nw=deals.filter(d=>!known.has(d.id)&&!d.exp);nw.forEach(d=>fresh.set(d.id,Date.now()));notify(nw);if(nw.length)toast(nw.length>1?nw.length+" nouvelles erreurs de prix détectées":"Nouvelle erreur de prix détectée"+(dropOf(nw[0])?" : −"+dropOf(nw[0])+" %":""))}
 known=new Set(ids);
 life=j.life&&Number.isFinite(j.life.med_min)?j.life:null;
 setSaved(j.savings);
 const sub=https(j.subscribe_url),fr=https(j.free_url);
 document.querySelectorAll(".tgpro").forEach(a=>{if(sub){a.href=sub;a.target="_blank";a.rel="noopener";a.removeAttribute("aria-disabled");a.textContent="S'abonner sur Telegram"}else{a.removeAttribute("href");a.setAttribute("aria-disabled","true");a.textContent="Premium bientôt disponible"}});
 if(fr)document.querySelectorAll(".tgfree").forEach(a=>{a.href=fr;a.target="_blank";a.rel="noopener"});
 bot=/^[A-Za-z0-9_]{5,32}$/.test(j.bot_username||"")?j.bot_username:"";build();
 if(bot)document.querySelectorAll(".tgbot").forEach(a=>{a.href="https://t.me/"+bot;a.target="_blank";a.rel="noopener"});
 const mb=Math.round(Number(j.members)||0);$("#members").textContent=mb>0?"Déjà "+mb.toLocaleString("fr-FR")+" membres reçoivent les alertes":"";
 top3();
 $("#src").textContent=(j.updated?"Veille mise à jour "+ago(j.updated):"Veille pas encore lancée")+(j.products>0?" · "+new Intl.NumberFormat("fr-FR",{notation:"compact"}).format(j.products)+" produits surveillés":"");setTimeout(render,0);
 if(!window._hashDone&&/^#d-/.test(location.hash)){window._hashDone=1;const c=document.getElementById(decodeURIComponent(location.hash.slice(1)));if(c)c.scrollIntoView()}
}).catch(()=>{if(!loaded){loaded=true;$("#src").textContent="Fil indisponible pour le moment.";render()}})}
function top3(){
 const t=deals.filter(d=>!d.locked&&!d.demo&&dropOf(d)!=null).sort((a,b)=>dropOf(b)-dropOf(a)).slice(0,3);
 $("#hof").hidden=!t.length;if(!t.length)return;
 $("#hofl").innerHTML=t.map(d=>`<li><a class="glass" href="${esc(pg(d)||"#d-"+d.id)}">${icon(d.c)}<span><b>${esc(d.t)}</b><small>${eur(d.p1)} au lieu de ${eur(d.p0)}${d.m?" · "+esc(d.m):""}</small></span><span class="shard">−${esc(dropOf(d))} %</span></a></li>`).join("");
}
let tt;function toast(m){const t=$("#toast");t.textContent=m;t.classList.add("on");clearTimeout(tt);tt=setTimeout(()=>t.classList.remove("on"),6000)}
function setSaved(sv){
 const v=Math.max(0,Number(sv&&sv.eur)||0),n=Math.max(0,Math.round(Number(sv&&sv.orders)||0));
 $("#savedn").textContent=n?"D'après "+n.toLocaleString("fr-FR")+" commande"+(n>1?"s":"")+" déclarée"+(n>1?"s":"")+" expédiée"+(n>1?"s":"")+" par les membres, au prix habituel relevé.":"Le compteur démarre avec les premières commandes déclarées expédiées.";
 $("#saved").hidden=!v;
 const from=saved??0;saved=v;const el=$("#savedv"),fmt=x=>Math.round(x).toLocaleString("fr-FR")+"\u00a0€";
 if(matchMedia("(prefers-reduced-motion: reduce)").matches||from===v){el.textContent=fmt(v);return}
 const t0=performance.now(),dur=1600;const step=t=>{const k=Math.min(1,(t-t0)/dur);el.textContent=fmt(from+(v-from)*(1-Math.pow(1-k,3)));if(k<1)requestAnimationFrame(step)};requestAnimationFrame(step);
}
load();
setInterval(()=>{for(const[k,t]of fresh)if(Date.now()-t>3e5)fresh.delete(k);if(!document.hidden)load();else if(!$("#grid").contains(document.activeElement))render()},6e4);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)load()});
/* ---------- Partage en image ---------- */
const SITE=(()=>{try{return new URL(document.querySelector('link[rel=canonical]').href)}catch(e){return new URL(location.href)}})();
let shDeal=null,shFmt="story",shBlob=null,shUrl="",shFrom=null;
let shLib;const lib=()=>shLib||(shLib=new Promise((res,rej)=>{const t=document.createElement("script");t.src="share.js";t.onload=res;t.onerror=rej;document.head.append(t)}));
const draw=(d,f)=>lib().then(()=>window.pbDraw(d,f,{CATS,dropOf,eur,host:SITE.host}));
async function renderShare(){
 const d=shDeal;if(!d)return;const im=$("#shimg"),vd=$("#shvid");im.removeAttribute("src");
 const isV=shFmt==="video";im.hidden=isV;vd.hidden=!isV;$("#shst").textContent="";
 if(isV){$("#shst").textContent="Création de la vidéo (10 s)…";$("#shgo").hidden=$("#shdl").hidden=true;
  shBlob=await lib().then(()=>window.pbVideo(d,{CATS,dropOf,eur,host:SITE.host})).catch(()=>null);
  if(shDeal!==d||shFmt!=="video")return;
  if(!shBlob){$("#shst").textContent="Votre navigateur ne sait pas créer de vidéo. Utilisez l'image story.";return}
  if(shUrl)URL.revokeObjectURL(shUrl);shUrl=URL.createObjectURL(shBlob);vd.src=shUrl;
  const ext=shBlob.type.includes("mp4")?"mp4":"webm",a=$("#shdl");a.hidden=false;a.href=shUrl;a.download="prixbug-"+d.id+"."+ext;
  $("#shst").textContent="Vidéo prête pour TikTok, Reels ou Shorts"+(ext==="webm"?" (format WebM : TikTok l'accepte, Instagram préfère le MP4 de Chrome récent ou Safari).":".");
  $("#shgo").hidden=!(navigator.canShare&&navigator.canShare({files:[new File([shBlob],"prixbug."+ext,{type:shBlob.type})]}));return}
 $("#shdl").hidden=false;
 shBlob=await draw(d,shFmt);if(!shBlob)return;if(shUrl)URL.revokeObjectURL(shUrl);shUrl=URL.createObjectURL(shBlob);
 im.width=shFmt==="story"?270:400;im.height=shFmt==="story"?480:400;im.src=shUrl;const a=$("#shdl");a.href=shUrl;a.download="prixbug-"+d.id+"-"+shFmt+".png";
 $("#shgo").hidden=!(navigator.canShare&&navigator.canShare({files:[new File([shBlob],"prixbug.png",{type:"image/png"})]}));
}
const link=d=>{if(pg(d))return new URL(pg(d),SITE.href).href;const u=new URL(SITE.href);u.hash="d-"+d.id;return u.href};
function openShare(id,from){shDeal=deals.find(d=>d.id===id);if(!shDeal)return;shFrom=from;$("#sh").showModal();renderShare()}
$("#sh").addEventListener("close",()=>{if(shFrom&&document.contains(shFrom))shFrom.focus()});
document.querySelectorAll("#sh [data-f]").forEach(b=>b.addEventListener("click",()=>{shFmt=b.dataset.f;document.querySelectorAll("#sh [data-f]").forEach(o=>o.setAttribute("aria-pressed",o===b));renderShare()}));
$("#shgo").addEventListener("click",async()=>{const d=shDeal;if(!d||!shBlob)return;const dr=dropOf(d);
 const ext=shBlob.type.includes("mp4")?"mp4":shBlob.type.includes("webm")?"webm":"png";
 try{await navigator.share({files:[new File([shBlob],"prixbug-"+d.id+"."+ext,{type:shBlob.type})],text:`Erreur de prix${dr?" (−"+dr+" %)":""} : ${d.t} à ${eur(d.p1)}${d.m?" chez "+d.m:""}. Repérée par PrixBug : ${link(d)}`})}catch(e){}});
$("#shcp").addEventListener("click",async()=>{try{await navigator.clipboard.writeText(link(shDeal));$("#shcp").textContent="Lien copié"}catch(e){$("#shcp").textContent=link(shDeal)}setTimeout(()=>$("#shcp").textContent="Copier le lien",2500)});
/* ---------- Notifications sur cet appareil (sans serveur, sans compte) ---------- */
const NK="pbn",canN="Notification"in window&&"serviceWorker"in navigator;
const nPrefs=()=>{try{return JSON.parse(localStorage.getItem(NK)||"null")}catch(e){return null}};
const nMatch=(p,d)=>{if(d.locked||d.exp)return false;const dr=dropOf(d);if(dr==null||dr<(p.min||70))return false;if(p.cats&&p.cats.length&&!p.cats.includes(d.c))return false;
 if(p.brands&&p.brands.length){const h=" "+(d.t||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ")+" ";return p.brands.some(b=>h.includes(" "+b.replace(/-/g," ")+" "))}return true};
function notify(list){const p=nPrefs();if(!p||!canN||Notification.permission!=="granted"||!document.hidden)return;
 navigator.serviceWorker.ready.then(r=>list.filter(d=>nMatch(p,d)).slice(0,3).forEach(d=>r.showNotification("Erreur de prix −"+dropOf(d)+" %",{body:d.t+" à "+eur(d.p1)+(d.m?" chez "+d.m:""),icon:"icon-192.png",badge:"icon-192.png",tag:d.id,data:{url:pg(d)||"./#d-"+d.id}})))}
function nState(){const p=nPrefs(),b=$("#bnotif");if(!canN){b.hidden=true;return}
 b.textContent=p&&Notification.permission==="granted"?"Notifications activées · couper":"Recevoir aussi sur cet appareil"}
async function nSync(p){const r=await navigator.serviceWorker.register("sw.js");await navigator.serviceWorker.ready;
 (r.active||navigator.serviceWorker.controller)?.postMessage({prefs:p});
 if("periodicSync"in r){try{p?await r.periodicSync.register("deals",{minInterval:15*6e4}):await r.periodicSync.unregister("deals")}catch(e){}}}
$("#bnotif").addEventListener("click",async()=>{
 if(nPrefs()&&Notification.permission==="granted"){localStorage.removeItem(NK);nSync(null);nState();$("#bnote").textContent="Notifications coupées sur cet appareil.";return}
 const perm=await Notification.requestPermission();if(perm!=="granted"){$("#bnote").textContent="Notifications refusées par le navigateur. Vous pouvez les autoriser dans ses réglages.";return}
 const {mask,used}=payload(),p={cats:CL.filter((c,i)=>mask>>i&1),min:+$("#bmin").value,brands:used};
 localStorage.setItem(NK,JSON.stringify(p));await nSync(p);nState();
 $("#bnote").textContent="C'est noté : cet appareil vous prévient quand une erreur correspond à vos réglages, tant que PrixBug est ouvert en arrière-plan ou installé sur l'écran d'accueil (Android, ordinateur). Pour ne rien rater, gardez aussi Telegram.";});
nState();if(canN&&nPrefs())navigator.serviceWorker.register("sw.js").catch(()=>{});
/* ---------- Inviter des amis ---------- */
$("#invite").addEventListener("click",async()=>{const url=SITE.origin+SITE.pathname,text="Les vraies erreurs de prix (−70 % et plus), vérifiées chez le marchand. Alertes gratuites :";
 if(navigator.share){try{await navigator.share({title:"PrixBug",text,url})}catch(e){}return}
 try{await navigator.clipboard.writeText(text+" "+url);$("#invite").textContent="Lien copié"}catch(e){$("#invite").textContent=url}setTimeout(()=>$("#invite").textContent="Inviter des amis",2500)});

/* ---------- L'eau des icônes réagit : défilement, souris, inclinaison du téléphone ---------- */
{/* L'eau ne s'anime que dans les icônes visibles à l'écran, pour rester légère. */
 const io="IntersectionObserver" in window&&new IntersectionObserver(es=>es.forEach(e=>e.target.style.setProperty("--ps",e.isIntersecting?"running":"paused")));
 const watch=()=>document.querySelectorAll(".tile,.step svg,.pic,.empty svg,.gem").forEach(el=>{if(io&&!el.dataset.w){el.dataset.w=1;io.observe(el)}else if(!io)el.style.setProperty("--ps","running")});
 window.pbWatch=watch;
 const go=()=>setTimeout(()=>{watch();document.documentElement.classList.add("lw")},1500);document.readyState==="complete"?go():addEventListener("load",go,{once:true})}
if(!matchMedia("(prefers-reduced-motion: reduce)").matches){
 const R=document.documentElement.style;let a=0,va=0,l=0,vl=0,ta=0,run=false,lastY=scrollY,lastX=null;
 const kick=()=>{if(!run){run=true;requestAnimationFrame(step)}};
 function step(){
  va+=(-(a-ta)*0.09)-va*0.08;a+=va;vl+=-l*0.12-vl*0.1;l+=vl;
  a=Math.max(-24,Math.min(24,a));l=Math.max(-7,Math.min(7,l));
  R.setProperty("--tilt",a.toFixed(2)+"deg");R.setProperty("--lift",l.toFixed(2)+"px");
  if(Math.abs(va)+Math.abs(vl)+Math.abs(a-ta)+Math.abs(l)>0.03)requestAnimationFrame(step);else run=false;
 }
 addEventListener("scroll",()=>{const dy=scrollY-lastY;lastY=scrollY;vl+=Math.max(-3,Math.min(3,dy*0.04));va+=Math.max(-2,Math.min(2,dy*0.02));kick()},{passive:true});
 addEventListener("pointermove",e=>{if(e.pointerType!=="mouse")return;if(lastX!=null){va+=Math.max(-3,Math.min(3,(e.clientX-lastX)*0.06));kick()}lastX=e.clientX},{passive:true});
 addEventListener("deviceorientation",e=>{if(e.gamma==null)return;const g=Math.max(-40,Math.min(40,e.gamma));ta=-g*0.55;kick()},{passive:true});
}
}
