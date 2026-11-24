"use strict";
/* Canvas charts: sparklines, line and bar plots, status bars, the 60 second strip. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
/* ---------- charts ---------- */
function cx(c){const r=c.getBoundingClientRect();if(r.width<5)return null;const d=devicePixelRatio||1,W=Math.round(r.width),H=Math.round(r.height);
 if(c.width!==W*d||c.height!==H*d){c.width=W*d;c.height=H*d}const g=c.getContext('2d');g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,W,H);return{g,W,H}}
function drawSpark(c,a,lvl){const k=cx(c);if(!k||a.length<2)return;const{g,W,H}=k;const mn=Math.min(...a),mx=Math.max(...a),r=(mx-mn)||1;
 g.strokeStyle=cssv({critical:'--critical',warning:'--warning',ok:'--ok'}[lvl]||'--accent');g.lineWidth=1.6;g.lineJoin='round';g.beginPath();
 a.forEach((v,i)=>{const x=i/(a.length-1)*W,y=H-3-(v-mn)/r*(H-6);i?g.lineTo(x,y):g.moveTo(x,y)});g.stroke()}
function axisTime(t,span){return span<=172800?dtf(t,{hour:'2-digit',minute:'2-digit'}):dtf(t,{day:'2-digit',month:'short'})}
let tipEl=null;const tip=$('tip');
function hook(c){if(c._hook)return;c._hook=1;const wrap=c.parentNode;const xh=document.createElement('div');xh.className='xh';wrap.appendChild(xh);
 c.addEventListener('pointermove',e=>{const r=c.getBoundingClientRect();const h=c._tip&&c._tip(e.clientX-r.left);if(!h){tip.style.display='none';xh.style.display='none';return}
  tip.innerHTML=h.html;tip.style.display='block';const tw=tip.offsetWidth;tip.style.left=Math.min(e.clientX+14,innerWidth-tw-8)+'px';tip.style.top=Math.max(e.clientY-tip.offsetHeight-10,6)+'px';
  xh.style.display='block';xh.style.left=h.x+'px'});
 c.addEventListener('pointerleave',()=>{tip.style.display='none';xh.style.display='none'})}
function plot(c,o){const k=cx(c);if(!k)return;hook(c);const{g,W,H}=k;const L=o.left||44,R=8,T=8,B=22,pw=W-L-R,ph=H-T-B,t0=o.t0,t1=o.t1,X=t=>L+(t-t0)/(t1-t0)*pw;
 let lo=o.yMin,hi=o.yMax;const vals=o.series.flatMap(s=>s.pts.map(p=>p[1])).filter(v=>v!=null);
 if(lo==null||hi==null){const mn=vals.length?Math.min(...vals):0,mx=vals.length?Math.max(...vals):1,pad=(mx-mn)*.12||1;if(lo==null)lo=o.floor0?Math.max(0,mn-pad):mn-pad;if(hi==null)hi=mx+pad}
 const Y=v=>T+ph-(v-lo)/(hi-lo)*ph,fmt=o.fmt||(v=>v.toFixed(o.dec||0));
 g.font='11px system-ui,sans-serif';g.lineWidth=1;
 for(let i=0;i<=4;i++){const v=lo+(hi-lo)*i/4,y=Math.round(Y(v))+.5;g.strokeStyle=cssv('--line');g.beginPath();g.moveTo(L,y);g.lineTo(W-R,y);g.stroke();g.fillStyle=cssv('--muted');g.textAlign='right';g.textBaseline='middle';g.fillText(fmt(v),L-6,y)}
 g.textAlign='center';g.textBaseline='top';g.fillStyle=cssv('--muted');for(let i=0;i<=4;i++){const t=t0+(t1-t0)*i/4;g.fillText(axisTime(t,t1-t0),Math.min(Math.max(X(t),L+16),W-R-16),H-B+7)}
 (o.lines||[]).forEach(l=>{if(l.y<lo||l.y>hi)return;g.save();g.setLineDash([5,4]);g.strokeStyle=cssv(l.color);g.beginPath();g.moveTo(L,Y(l.y));g.lineTo(W-R,Y(l.y));g.stroke();g.restore()});
 const gap=(o.bucket||60)*3;
 o.series.forEach(s=>{if(s.type==='bar'){const bw=Math.max(1,o.bucket/(t1-t0)*pw-1);s.pts.forEach(p=>{if(p[1]==null)return;g.fillStyle=s.color(p);const y=Y(Math.max(p[1],lo)),y0=Y(Math.max(lo,0));g.fillRect(X(p[0]),Math.min(y,y0),bw,Math.max(1,Math.abs(y0-y)))});return}
  g.strokeStyle=s.color[0]==='#'?s.color:cssv(s.color);g.lineWidth=1.8;g.lineJoin='round';g.beginPath();let prev=null;
  s.pts.forEach(p=>{if(p[1]==null){prev=null;return}const x=X(p[0]),y=Y(p[1]);if(prev==null||p[0]-prev>gap)g.moveTo(x,y);else g.lineTo(x,y);prev=p[0]});g.stroke()});
 c._tip=mx=>{const t=t0+(mx-L)/pw*(t1-t0);if(mx<L||mx>W-R)return null;const rows=[];let best=null;
  o.series.forEach(s=>{let b=null;for(const p of s.pts){if(!b||Math.abs(p[0]-t)<Math.abs(b[0]-t))b=p}if(b&&Math.abs(b[0]-t)<=(o.bucket||60)*1.5&&b[1]!=null){rows.push(esc(s.name)+': <b>'+fmt(b[1])+(o.unit||'')+'</b>');best=best||b}});
  if(!best)return null;return{x:X(best[0]),html:'<div class="muted">'+dtf(best[0],{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})+'</div>'+rows.join('<br>')}}}
function statusBars(c,rows,b,t0,t1){const k=cx(c);if(!k)return;hook(c);const{g,W,H}=k;const L=44,R=8,pw=W-L-R;const X=t=>L+(t-t0)/(t1-t0)*pw,bw=Math.max(1,b/(t1-t0)*pw);
 g.fillStyle=cssv('--panel2');g.fillRect(L,4,pw,H-24);const col={ok:'--ok',warning:'--warning',critical:'--critical',info:'--info'};
 rows.forEach(r=>{g.fillStyle=cssv(col[lvlOf(r[1])]);g.fillRect(X(r[0]),4,bw+.6,H-24)});
 g.font='11px system-ui,sans-serif';g.fillStyle=cssv('--muted');g.textAlign='center';g.textBaseline='top';for(let i=0;i<=4;i++){const t=t0+(t1-t0)*i/4;g.fillText(axisTime(t,t1-t0),Math.min(Math.max(X(t),L+16),W-R-16),H-16)}
 c._tip=mx=>{const t=t0+(mx-L)/pw*(t1-t0);const r=rows.find(r=>t>=r[0]&&t<r[0]+b);if(!r)return null;return{x:X(r[0])+bw/2,html:'<div class="muted">'+dtf(r[0],{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})+' · '+dur(b)+'</div><b>'+esc(titleOf(r[1]))+'</b><br>'+Math.round(100*r[3]/r[2])+'% ready'}}}
function drawStrip(){if(!S)return;const c=$('strip'),k=cx(c);if(!k)return;const{g,W,H}=k,n=S.live.length,w=W/n;const col={G:'#2DD4A0',R:'#E5484D',U:'#A78BFA',g:'#9FE8CF',r:'#F4A6A8',D:'#4A5568',W:'#e5e7eb',N:'transparent'};
 for(let i=0;i<n;i++){g.fillStyle=col[S.live[i]];g.fillRect(i*w,4,Math.ceil(w),H-8)}}
let DAY=null;
async function loadDay(){if(tab!=='overview')return;try{const T=await api('/api/trends?hours=24');DAY=T;drawDay()}catch(e){}clearTimeout(loadDay.h);loadDay.h=setTimeout(loadDay,60000)}
function drawDay(){if(DAY&&tab==='overview')statusBars($('day'),DAY.status,DAY.bucket,DAY.since,DAY.now)}
async function loadRecent(){if(tab!=='overview')return;try{const ev=await api('/api/events?limit=5');
 $('recent').innerHTML=ev.map(e=>'<li class="'+esc(e.level)+'"><span class="dot"></span><span class="sr">'+esc(e.level)+': </span><div><div>'+esc(e.message)+'</div><div class="t">'+tm(e.ts)+'</div></div></li>').join('')||'<li class="muted">No events yet</li>'}catch(e){}
 try{const b=await api('/api/beeps?limit=200');BEEPS=b;renderChecks();const g=b.slice(0,40).map(x=>x.gap).filter(x=>x&&x<600).sort((p,q)=>p-q);
  $('beepsum').textContent=b.length?b.length+' beeps logged'+(g.length?' · usual gap '+g[g.length>>1].toFixed(1)+' s':''):'None yet. The microphone listens all the time ('+(window.AUD||'')+').';
  $('beeplist').innerHTML=b.slice(0,4).map(x=>'<li class="info"><span class="dot"></span><div><div>'+x.dur.toFixed(2)+' s · '+x.freq+' Hz · loudness '+x.rms+(x.gap?' · '+x.gap.toFixed(1)+' s after previous':'')+'</div><div class="t">'+tm(x.ts)+'</div></div></li>').join('')}catch(e){}
 clearTimeout(loadRecent.h);loadRecent.h=setTimeout(loadRecent,10000)}
function redrawAll(){drawStrip();drawOverlay();drawDay();if(tab==='trends')drawTrends();if(tab==='system'&&SYS)renderSystem()}
addEventListener('resize',()=>{clearTimeout(redrawAll.h);redrawAll.h=setTimeout(redrawAll,120)});
