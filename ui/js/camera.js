"use strict";
/* Live camera, the status-light box editor, and the tool buttons. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
/* ---------- video + box editor ---------- */
let live=false,liveTimer=null,edit=null,act=null;
function liveOn(){live=true;clearTimeout(liveTimer);liveTimer=setTimeout(()=>edit?liveOn():liveOff(),120000);
 $('stream').src='/stream.mjpg?'+Date.now();$('stream').style.visibility='visible';$('vpaused').style.display='none';$('video').classList.remove('idle');$('t-live').textContent='Hide live camera';$('b-live').classList.add('on')}
function liveOff(){live=false;clearTimeout(liveTimer);$('stream').removeAttribute('src');$('stream').style.visibility='hidden';$('vpaused').style.display='flex';$('video').classList.add('idle');$('vmsg').style.display='none';$('t-live').textContent='Show live camera';$('b-live').classList.remove('on')}
$('b-live').onclick=()=>live?liveOff():liveOn();$('b-live2').onclick=liveOn;
document.addEventListener('visibilitychange',()=>{if(document.hidden&&live)liveOff()});
$('stream').onerror=()=>{if(live)setTimeout(()=>{if(live)$('stream').src='/stream.mjpg?'+Date.now()},3000)};$('stream').onload=drawOverlay;
function imgRect(){const v=$('video'),img=$('stream'),W=v.clientWidth,H=v.clientHeight,iw=img.naturalWidth||4,ih=img.naturalHeight||3,s=Math.min(W/iw,H/ih);return{x:(W-iw*s)/2,y:(H-ih*s)/2,w:iw*s,h:ih*s}}
const HS=12;
function boxPx(roi){const r=imgRect();return{x:r.x+roi[0]*r.w,y:r.y+roi[1]*r.h,w:roi[2]*r.w,h:roi[3]*r.h}}
function drawOverlay(){const c=$('ov'),v=$('video'),d=devicePixelRatio||1;c.width=v.clientWidth*d;c.height=v.clientHeight*d;const g=c.getContext('2d');g.scale(d,d);
 const roi=edit||(S&&S.roi);if(!roi||!live)return;const b=boxPx(roi),W=v.clientWidth,H=v.clientHeight,col=edit?'#facc15':cssv({ok:'--ok',warning:'--warning',critical:'--critical',info:'--info'}[S?S.level:'info']);
 g.fillStyle='rgba(0,0,0,.35)';g.fillRect(0,0,W,b.y);g.fillRect(0,b.y+b.h,W,H-b.y-b.h);g.fillRect(0,b.y,b.x,b.h);g.fillRect(b.x+b.w,b.y,W-b.x-b.w,b.h);
 g.strokeStyle=col;g.lineWidth=2.5;g.strokeRect(b.x,b.y,b.w,b.h);
 if(edit){g.fillStyle=col;for(const[px,py]of[[b.x,b.y],[b.x+b.w,b.y],[b.x,b.y+b.h],[b.x+b.w,b.y+b.h]])g.fillRect(px-HS/2,py-HS/2,HS,HS)}
 const lab=edit?'Adjusting':(S&&S.light?({G:'GREEN FLASH',R:'RED FLASH',U:'FLASH',g:'GREEN ON',r:'RED ON',D:'OFF',W:'WASHED OUT'}[S.light.kind]):'');
 if(lab){g.font='600 12px Manrope,system-ui';const tw=g.measureText(lab).width+10,ly=b.y>22?b.y-20:b.y+b.h+2;g.fillStyle=col;g.fillRect(b.x,ly,tw,18);g.fillStyle=edit?'#000':'#fff';g.fillText(lab,b.x+5,ly+13)}}
function pos(e){const r=imgRect(),b=$('ov').getBoundingClientRect();return[Math.min(Math.max((e.clientX-b.left-r.x)/r.w,0),1),Math.min(Math.max((e.clientY-b.top-r.y)/r.h,0),1)]}
function fix(r){let[x,y,w,h]=r;w=Math.min(Math.max(w,.01),1);h=Math.min(Math.max(h,.01),1);x=Math.min(Math.max(x,0),1-w);y=Math.min(Math.max(y,0),1-h);return[x,y,w,h]}
function startEdit(){edit=(S&&S.roi)?S.roi.slice():[.42,.4,.16,.2];$('video').classList.add('edit');$('boxbar').classList.remove('hidden');$('b-edit').classList.add('on');
 $('hint').textContent='Drag the box to move it, drag a corner to resize, or drag anywhere else to draw a new one. Arrow keys move it (Shift + arrows resize). Enter saves, Esc cancels.';drawOverlay()}
function endEdit(){edit=null;act=null;$('video').classList.remove('edit');$('boxbar').classList.add('hidden');$('b-edit').classList.remove('on');drawOverlay()}
async function saveBox(){if(!edit)return;const r=await api('/api/roi',{roi:edit});if(r.ok){endEdit();toast('Box saved. Watching the new area.')}else toast(r.error||'Could not save the box.')}
$('b-edit').onclick=()=>{if(!edit&&!live)liveOn();edit?endEdit():startEdit()};$('b-cancel').onclick=endEdit;$('b-savebox').onclick=saveBox;
function nudge(k,big){if(!edit)return;const s=big?.02:.005;let[x,y,w,h]=edit;
 if(k==='ArrowLeft')x-=s;else if(k==='ArrowRight')x+=s;else if(k==='ArrowUp')y-=s;else if(k==='ArrowDown')y+=s;
 else if(k==='w+'){x-=s/2;w+=s}else if(k==='w-'){x+=s/2;w-=s}else if(k==='h+'){y-=s/2;h+=s}else if(k==='h-'){y+=s/2;h-=s}
 edit=fix([x,y,w,h]);drawOverlay()}
$('boxbar').onclick=e=>{const k=e.target.closest('button')?.dataset.k;if(k)nudge(k,e.shiftKey)};
document.addEventListener('keydown',e=>{if(!edit||/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName))return;const map={ArrowLeft:'w-',ArrowRight:'w+',ArrowUp:'h+',ArrowDown:'h-'};
 if(e.key in map){e.preventDefault();nudge(e.shiftKey?map[e.key]:e.key,false)}else if(e.key==='Enter'){e.preventDefault();saveBox()}else if(e.key==='Escape')endEdit()});
$('ov').onpointerdown=e=>{if(!edit)return;e.preventDefault();$('ov').setPointerCapture(e.pointerId);const p=pos(e),b=boxPx(edit),bb=$('ov').getBoundingClientRect(),mx=e.clientX-bb.left,my=e.clientY-bb.top;
 const cs={nw:[b.x,b.y],ne:[b.x+b.w,b.y],sw:[b.x,b.y+b.h],se:[b.x+b.w,b.y+b.h]};
 for(const k in cs)if(Math.abs(mx-cs[k][0])<=HS&&Math.abs(my-cs[k][1])<=HS){act={mode:'resize',k,r0:edit.slice()};return}
 if(mx>=b.x&&mx<=b.x+b.w&&my>=b.y&&my<=b.y+b.h){act={mode:'move',p0:p,r0:edit.slice()};return}
 act={mode:'new',p0:p};edit=[p[0],p[1],.01,.01];drawOverlay()};
$('ov').onpointermove=e=>{if(!act)return;const p=pos(e);
 if(act.mode==='move'){const r=act.r0;edit=fix([r[0]+p[0]-act.p0[0],r[1]+p[1]-act.p0[1],r[2],r[3]])}
 else{let ax,ay;if(act.mode==='new'){[ax,ay]=act.p0}else{const r=act.r0;ax=act.k.includes('w')?r[0]+r[2]:r[0];ay=act.k.includes('n')?r[1]+r[3]:r[1]}
  edit=fix([Math.min(ax,p[0]),Math.min(ay,p[1]),Math.abs(p[0]-ax),Math.abs(p[1]-ay)])}drawOverlay()};
$('ov').onpointerup=()=>{act=null};
/* ---------- action buttons ---------- */
$('b-find').onclick=async()=>{if(!live)liveOn();const r=await api('/api/find',{});toast(r.ok?'Searching for the flashing light for about '+((CFG&&CFG.detection.find_seconds)||30)+' s. Keep the camera still.':r.error)};
$('b-zoom').onclick=async()=>{const r=await api('/api/zoom',{in:!(S&&S.zoomed)});toast(r.ok?'Camera restarting with the new zoom...':r.error)};
$('b-test').onclick=async()=>{const r=await api('/api/test-alert',{});toast(r.ok?'Test alert queued for: '+r.channels.join(', '):r.error)};
const report=()=>{location.href='/api/diagnostics'};$('b-report').onclick=report;$('b-report2').onclick=report;
async function restartMonitor(){if(!confirm('Restart the monitor? It is unavailable for about 1-2 minutes.'))return;await api('/api/restart',{});toast('Restarting... this page reconnects by itself.')}
$('b-restart').onclick=restartMonitor;$('b-restart2').onclick=restartMonitor;
$('b-doff').onclick=async()=>{if(!confirm('Switch the dashboard off? Monitoring and alerts keep running. Switch it on again on the Pi with:  python3 aedmon.py --dashboard'))return;
 const r=await api('/api/dashboard/off',{});toast(r.ok?r.message:r.error)};
$('b-keep').onclick=async()=>{const r=await api('/api/dashboard/keep',{minutes:60});toast(r.ok?'Dashboard kept on for 60 more minutes.':r.error)};
