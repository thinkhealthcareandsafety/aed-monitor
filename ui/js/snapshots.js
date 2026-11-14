"use strict";
/* Snapshots page and the full-size viewer. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
/* ---------- snapshots + lightbox ---------- */
let SN=[],SNV=[],lbi=0;
async function loadSnaps(){pageLoading('snaps');let raw;try{raw=await api('/api/snapshots')}catch(e){return pageFail('snaps','Could not load the snapshots.',loadSnaps)}pageOK('snaps');SN=raw.map(n=>{const m=n.match(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)_(\w+)/);return{n,st:m?m[7]:'',t:m?new Date(+m[1],m[2]-1,+m[3],+m[4],+m[5],+m[6]).getTime()/1000:0}});
 const kinds=[...new Set(SN.map(s=>s.st))].filter(Boolean);$('sn-filter').innerHTML='<option value="">All statuses</option>'+kinds.map(k=>'<option value="'+esc(k)+'">'+esc(titleOf(k))+'</option>').join('');drawSnaps()}
function drawSnaps(){const f=$('sn-filter').value;SNV=SN.filter(s=>!f||s.st===f);
 $('snaps').innerHTML=SNV.map((s,i)=>'<button data-i="'+i+'" class="'+lvlOf(s.st)+'"><img loading="lazy" src="/snapshots/'+encodeURIComponent(s.n)+'" alt="">'+esc(titleOf(s.st))+'<br><span class="muted">'+(s.t?tm(s.t):'')+'</span></button>').join('')||'<p class="muted">No snapshots yet.</p>'}
$('sn-filter').onchange=drawSnaps;$('snaps').onclick=e=>{const b=e.target.closest('button[data-i]');if(b)lbOpen(+b.dataset.i)};
let lbFrom=null;function lbOpen(i){if(!SNV.length)return;if($('lb').style.display!=='flex'){lbFrom=document.activeElement;setTimeout(()=>$('lb-x').focus(),0)}lbi=(i+SNV.length)%SNV.length;const s=SNV[lbi];$('lbimg').src='/snapshots/'+encodeURIComponent(s.n);$('lb-dl').href='/snapshots/'+encodeURIComponent(s.n);$('lb-dl').download=s.n;$('lbcap').textContent=titleOf(s.st)+' · '+(s.t?tm(s.t):'')+'  ('+(lbi+1)+'/'+SNV.length+')';$('lb').style.display='flex'}
const lbClose=()=>{$('lb').style.display='none';if(lbFrom&&lbFrom.focus)lbFrom.focus()};$('lb-x').onclick=lbClose;$('lb-prev').onclick=()=>lbOpen(lbi-1);$('lb-next').onclick=()=>lbOpen(lbi+1);$('lb').onclick=e=>{if(e.target.id==='lb')lbClose()};
document.addEventListener('keydown',e=>{if($('lb').style.display!=='flex')return;if(e.key==='Escape')lbClose();if(e.key==='ArrowLeft')lbOpen(lbi-1);if(e.key==='ArrowRight')lbOpen(lbi+1)});
