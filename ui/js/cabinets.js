"use strict";
/* Cabinets page: the fleet list. This unit is one row today; the same table will list many cabinets once the central system is connected. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
let cabFilter='all',cabQ='';
function cabModel(){if(!S)return null;const f=fleetState(),ex=S.expiry||{},dr=S.door||{},ar=S.alerts.results[0];
 return{f,name:S.site.name,loc:S.site.location||'',level:f==='offline'?'critical':S.level,title:f==='offline'?'Offline':S.title,
  r24:S.ready_24h,flash:S.last_flash?dur(S.last_flash.ago)+' ago':'none yet',pads:ex.pads||{},bat:ex.battery||{},
  door:dr.enabled?(dr.state==='open'?'Open':dr.state==='closed'?'Closed':'Starting'):'Not fitted',doorLvl:dr.enabled&&dr.state==='open'?'warning':'',
  alerts:S.alerts.channels.length?S.alerts.channels.join(', '):'Not set',alertFail:!!(ar&&!ar.ok),ver:S.version}}
function expCell(x){if(!x||x.days==null)return'<span class="muted">not set</span>';const lv=x.level==='none'?'':x.level;return'<span class="dtxt '+lv+'">'+esc(daysTxt(x.days))+'</span>'}
function renderCabinets(){const m=cabModel();if(!m)return;
 const cats={ready:m.f==='ready',attention:m.f==='attention',offline:m.f==='offline'};
 const shown=[m].filter(x=>(cabFilter==='all'||cats[cabFilter])&&(!cabQ||(x.name+' '+x.loc).toLowerCase().includes(cabQ)));
 const chip=(l,v,lvl)=>'<div class="sumchip '+(lvl||'')+'"><span>'+esc(l)+'</span><b>'+esc(v)+'</b></div>';
 const soon=[m.pads,m.bat].filter(x=>x.days!=null&&x.days<=30).length;
 $('cab-sum').innerHTML=chip('Cabinets','1')+chip('Ready',cats.ready?'1':'0',cats.ready?'ok':'')+chip('Attention',cats.attention?'1':'0',cats.attention?(S.level==='critical'?'critical':'warning'):'')+chip('Offline',cats.offline?'1':'0',cats.offline?'critical':'')+chip('Pads or battery due in 30 days',String(soon),soon?'warning':'');
 $('cab-count').textContent=shown.length+' of 1 shown';
 $('cab-body').innerHTML=shown.map(x=>'<tr><td><button class="rowlink" data-open="1"><b>'+esc(x.name)+'</b><small>'+esc(x.loc||'No location set')+'</small></button></td>'+
  '<td><span class="badge '+x.level+'">'+esc(x.title)+'</span></td><td>'+pct(x.r24)+'</td><td>'+esc(x.flash)+'</td><td>'+expCell(x.pads)+'</td><td>'+expCell(x.bat)+'</td>'+
  '<td><span class="dtxt '+x.doorLvl+'">'+esc(x.door)+'</span></td><td><span class="dtxt '+(x.alertFail?'critical':'')+'">'+esc(x.alerts)+(x.alertFail?' (last failed)':'')+'</span></td><td>'+esc(x.ver)+'</td></tr>').join('')||'<tr><td colspan="9" class="muted">No cabinet matches this filter.</td></tr>'}
$('cab-filter').onclick=e=>{const b=e.target.closest('button[data-f]');if(!b)return;cabFilter=b.dataset.f;qa('#cab-filter button').forEach(x=>x.classList.toggle('on',x===b));renderCabinets()};
$('cab-q').oninput=e=>{cabQ=e.target.value.trim().toLowerCase();renderCabinets()};
$('cab-body').onclick=e=>{if(e.target.closest('[data-open]'))showTab('overview')};
