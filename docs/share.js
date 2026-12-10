/* PrixBug : image de partage (chargée au premier clic sur « Partager »). */
(()=>{
const logo=new Image();logo.src="favicon.svg";
function rr(x,c,y,w,h,r){x.beginPath();x.roundRect?x.roundRect(c,y,w,h,r):x.rect(c,y,w,h)}
function wrapText(x,t,w,max){const words=t.split(/\s+/),out=[];let l="";for(const wd of words){const n=l?l+" "+wd:wd;if(x.measureText(n).width>w&&l){out.push(l);l=wd;if(out.length===max)break}else l=n}if(out.length<max&&l)out.push(l);if(out.length===max&&words.join(" ")!==out.join(" ")){let last=out[max-1];while(x.measureText(last+"…").width>w&&last.length)last=last.slice(0,-1);out[max-1]=last+"…"}return out}
const prep=async()=>{try{await Promise.all([document.fonts.load('800 80px "Inter Tight"'),document.fonts.load('600 40px Inter'),logo.decode()])}catch(e){}};
window.pbDraw=async function(d,fmt,o){await prep();const f=frame(d,fmt,o);return new Promise(r=>f.toBlob(r,"image/png"))};
function frame(d,fmt,{CATS,dropOf,eur,host}){
 const W=1080,H=fmt==="story"?1920:1080,S=H===1920,c=document.createElement("canvas");c.width=W;c.height=H*1.5;const x=c.getContext("2d");let g;
 const T='"Inter Tight",Inter,sans-serif',I='Inter,sans-serif';x.textBaseline="alphabetic";
 let y=S?60:46;const lg=S?120:84;
 if(logo.complete&&logo.naturalWidth)x.drawImage(logo,W/2-lg/2,y-lg*.35,lg,lg);
 y+=lg*.65+(S?90:60);x.textAlign="center";x.font=`800 ${S?84:60}px ${T}`;
 const w1=x.measureText("Prix").width,w2=x.measureText("Bug").width;x.textAlign="left";x.fillStyle="#f3f0ff";x.fillText("Prix",W/2-(w1+w2)/2,y);x.fillStyle="#b9a4ff";x.fillText("Bug",W/2-(w1+w2)/2+w1,y);
 x.textAlign="center";x.font=`700 ${S?32:26}px ${I}`;x.fillStyle="#ff8cc4";y+=S?70:52;x.fillText("ERREUR DE PRIX VÉRIFIÉE",W/2,y);
 const cx=70,cw=W-140,cy=y+(S?60:36);
 const dr=dropOf(d);let iy=cy+(S?70:46);
 if(S){const gs=300,gx=W/2-gs/2;g=x.createRadialGradient(W/2,iy+gs/2,0,W/2,iy+gs/2,gs*.9);g.addColorStop(0,"rgba(109,58,224,.5)");g.addColorStop(1,"rgba(109,58,224,0)");x.fillStyle=g;x.fillRect(cx,iy-40,cw,gs+80);
  x.save();rr(x,gx,iy,gs,gs,70);x.clip();x.fillStyle="rgba(255,255,255,.06)";x.fillRect(gx,iy,gs,gs);g=x.createLinearGradient(0,iy+gs*.5,0,iy+gs);g.addColorStop(0,"#c3a6ff");g.addColorStop(1,"#5a2bd0");x.fillStyle=g;x.beginPath();x.moveTo(gx,iy+gs*.56);x.bezierCurveTo(gx+gs*.3,iy+gs*.46,gx+gs*.6,iy+gs*.66,gx+gs,iy+gs*.52);x.lineTo(gx+gs,iy+gs);x.lineTo(gx,iy+gs);x.fill();x.restore();
  rr(x,gx,iy,gs,gs,70);x.strokeStyle="#e7e0ff";x.lineWidth=10;x.stroke();
  x.save();x.translate(gx,iy);x.scale(gs/100,gs/100);x.strokeStyle="#fff";x.lineWidth=3.5;x.lineCap=x.lineJoin="round";x.stroke(new Path2D(CATS[d.c]||CATS.Autre));x.restore();iy+=gs+70}
 if(dr!=null){x.font=`800 ${S?84:66}px ${T}`;const tx="−"+dr+" %",tw=x.measureText(tx).width+80,th=S?120:96;g=x.createLinearGradient(W/2-tw/2,0,W/2+tw/2,0);g.addColorStop(0,"#ff5ca8");g.addColorStop(1,"#c43be0");x.fillStyle=g;rr(x,W/2-tw/2,iy,tw,th,th/2);x.fill();x.fillStyle="#fff";x.fillText(tx,W/2,iy+th*.72);iy+=th+(S?80:56)}
 x.font=`600 ${S?54:44}px ${I}`;x.fillStyle="#f3f0ff";for(const l of wrapText(x,d.t||"",cw-120,S?3:2)){x.fillText(l,W/2,iy);iy+=S?70:56}
 x.font=`500 ${S?34:28}px ${I}`;x.fillStyle="#a39cc0";iy+=S?10:4;x.fillText([d.m,d.c].filter(Boolean).join("  ·  "),W/2,iy);
 iy+=S?150:110;x.font=`800 ${S?150:110}px ${T}`;x.fillStyle="#b9a4ff";const nowT=eur(d.p1);x.fillText(nowT,W/2,iy);
 if(d.p0>0){iy+=S?80:62;x.font=`500 ${S?52:40}px ${I}`;x.fillStyle="#a39cc0";const wt=eur(d.p0),ww=x.measureText(wt).width;x.fillText(wt,W/2,iy);x.fillRect(W/2-ww/2,iy-(S?17:13),ww,S?4:3)}
 x.font=`500 ${S?28:24}px ${I}`;x.fillStyle="#a39cc0";iy+=S?80:58;
 const when=new Date(d.checked_at||d.at).toLocaleString("fr-FR",{day:"numeric",month:"long",hour:"2-digit",minute:"2-digit"});
 x.fillText("Prix vérifié chez le marchand le "+when+".",W/2,iy);iy+=S?40:34;x.fillText("Il peut avoir expiré depuis.",W/2,iy);
 const ch=iy+(S?60:40)-cy;
 x.globalCompositeOperation="destination-over";
 g=x.createLinearGradient(0,cy,0,cy+ch);g.addColorStop(0,"#1b1528");g.addColorStop(1,"#0c0a14");x.fillStyle=g;rr(x,cx,cy,cw,ch,S?56:44);x.fill();
 x.globalCompositeOperation="source-over";rr(x,cx,cy,cw,ch,S?56:44);x.strokeStyle="rgba(185,164,255,.35)";x.lineWidth=3;x.stroke();
 let fy=cy+ch+(S?110:72);x.font=`700 ${S?40:32}px ${I}`;x.fillStyle="#f3f0ff";x.fillText("Alertes gratuites sur "+host,W/2,fy);
 const used=fy+(S?40:28),f=document.createElement("canvas");f.width=W;f.height=H;const o=f.getContext("2d");
 o.fillStyle="#07060d";o.fillRect(0,0,W,H);
 g=o.createRadialGradient(W/2,H*.2,0,W/2,H*.2,W*.8);g.addColorStop(0,"rgba(109,58,224,.55)");g.addColorStop(1,"rgba(109,58,224,0)");o.fillStyle=g;o.fillRect(0,0,W,H);
 g=o.createRadialGradient(W*.9,H*.95,0,W*.9,H*.95,W*.6);g.addColorStop(0,"rgba(255,92,168,.22)");g.addColorStop(1,"rgba(255,92,168,0)");o.fillStyle=g;o.fillRect(0,0,W,H);
 const sc=Math.min(1,(H-40)/used),off=Math.max(0,(H-used*sc)/2);
 o.drawImage(c,0,0,W,used,(W-W*sc)/2,off,W*sc,used*sc);
 return f;
}
/* Vidéo 9:16 de 10 s pour TikTok, Reels et Shorts : le prix dégringole du prix habituel au prix de l'erreur. */
window.pbVideo=async function(d,o){
 if(!window.MediaRecorder||!HTMLCanvasElement.prototype.captureStream)return null;
 await prep();
 const types=["video/mp4;codecs=avc1.42E01E","video/mp4","video/webm;codecs=vp9","video/webm"],type=types.find(t=>MediaRecorder.isTypeSupported(t));if(!type)return null;
 const W=720,H=1280,v=document.createElement("canvas");v.width=W;v.height=H;const x=v.getContext("2d");
 const p0=d.p0>0?d.p0:d.p1,ease=k=>1-Math.pow(1-k,3);let last=null,lastP=null;
 const at=p=>{if(p===lastP)return last;lastP=p;return last=frame({...d,p1:p},"story",o)};
 const final=frame(d,"story",o),D=10000,FALL=[700,3200];
 const stream=v.captureStream(30),rec=new MediaRecorder(stream,{mimeType:type,videoBitsPerSecond:5e6}),chunks=[];
 rec.ondataavailable=e=>e.data.size&&chunks.push(e.data);
 const done=new Promise(r=>rec.onstop=r);rec.start(500);
 const t0=performance.now();
 await new Promise(res=>{const step=()=>{const t=performance.now()-t0;
  let img=final,z=1;
  if(t<FALL[1]){const k=Math.max(0,Math.min(1,(t-FALL[0])/(FALL[1]-FALL[0])));const p=Math.round((p0+(d.p1-p0)*ease(k))*100)/100;img=k>=1?final:at(Math.round(p*(k<.9?1:100))/(k<.9?1:100))}
  else z=t<FALL[1]+400?1.06-.06*((t-FALL[1])/400):1+.03*((t-FALL[1]-400)/(D-FALL[1]-400));
  x.fillStyle="#07060d";x.fillRect(0,0,W,H);x.save();x.translate(W/2,H/2);x.scale(z,z);x.drawImage(img,-W/2,-H/2,W,H);x.restore();
  if(t<400){x.fillStyle=`rgba(7,6,13,${1-t/400})`;x.fillRect(0,0,W,H)}
  if(t<D)requestAnimationFrame(step);else res()};requestAnimationFrame(step)});
 rec.stop();await done;stream.getTracks().forEach(t=>t.stop());
 return new Blob(chunks,{type:type.split(";")[0]});
}
})();
