"use strict";
/* Events page. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
/* ---------- events ---------- */
let EV=[],evMore=true,evBusy=false;const EVN=100;
async function loadEvents(reset){if(evBusy)return;evBusy=true;pageLoading('events');try{if(reset){EV=[];evMore=true}
 const url='/api/events?limit='+EVN+'&offset='+EV.length+'&level='+encodeURIComponent($('ev-level').value)+'&q='+encodeURIComponent($('ev-q').value.trim());
 const rows=await api(url);pageOK('events');EV=EV.concat(rows);evMore=rows.length===EVN;
 $('evbody').innerHTML=EV.map(e=>'<tr class="'+esc(e.level)+'"><td style="white-space:nowrap">'+tm(e.ts)+'</td><td><span class="badge '+esc(e.level)+'">'+esc(titleOf(e.status))+'</span></td><td>'+esc(e.message)+'</td><td>'+(e.snapshot?'<a href="/snapshots/'+encodeURIComponent(e.snapshot)+'" target="_blank" rel="noopener">view</a>':'')+'</td></tr>').join('')||'<tr><td colspan="4" class="muted">Nothing found.</td></tr>';
 $('ev-count').textContent=EV.length+' shown';$('b-more').classList.toggle('hidden',!evMore)}catch(e){pageFail('events','Could not load the events.',()=>loadEvents(true))}evBusy=false}
$('ev-level').onchange=()=>loadEvents(true);let evT;$('ev-q').oninput=()=>{clearTimeout(evT);evT=setTimeout(()=>loadEvents(true),350)};$('b-more').onclick=()=>loadEvents(false);
$('evmode').onclick=e=>{const b=e.target.closest('button');if(!b)return;qa('#evmode button').forEach(x=>x.classList.toggle('on',x===b));$('ev-events').classList.toggle('hidden',b.dataset.m!=='events');$('ev-alerts').classList.toggle('hidden',b.dataset.m!=='alerts');if(b.dataset.m==='alerts')renderAlerts()};
function renderAlerts(){const r=(S&&S.alerts.results)||[];$('albody').innerHTML=r.map(a=>'<tr><td>'+tm(a.ts)+'</td><td>'+esc(a.channel)+'</td><td>'+esc(a.kind)+'</td><td><span class="badge '+(a.ok?'ok':'critical')+'">'+(a.ok?'delivered':'FAILED')+'</span></td><td>'+esc(a.error||'')+'</td></tr>').join('')||'<tr><td colspan="5" class="muted">No alerts sent since the monitor started.</td></tr>'}
const cell=v=>{v=String(v??'');if(/^[=+\-@\t\r]/.test(v))v="'"+v;return'"'+v.replace(/"/g,'""')+'"'};
$('b-csv').onclick=()=>{const rows=[['time','level','status','message','snapshot']].concat(EV.map(e=>[new Date(e.ts*1000).toISOString(),e.level,e.status,e.message,e.snapshot]));
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows.map(r=>r.map(cell).join(',')).join('\n')],{type:'text/csv'}));a.download='aed_events.csv';a.click()};
