"use strict";
/* Calls page: the call list (who the cabinet calls, in order) and the call log. The server refuses emergency numbers; this page shows what it refused. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
const CALL_MAX=10;let CALLS={enabled:false,ring:30,list:[]},CALLS0='';
const callSnap=()=>JSON.stringify(CALLS);
function callsFromCfg(){const c=(CFG&&CFG.call)||{};CALLS={enabled:!!c.enabled,ring:c.ring_seconds||30,list:(c.list||[]).map(x=>({name:x.name,target:x.target}))};CALLS0=callSnap()}
function callState(){const n=CALLS.list.length,pill=$('call-state');
 const on=S&&S.call?S.call.enabled:CALLS.enabled;
 pill.className='pill'+(on&&n?'':' warn');pill.innerHTML='<i style="background:var(--'+(on&&n?'ok':'warning')+')"></i>'+(on?(n?'On · '+n+' contact'+(n>1?'s':''):'On · no contacts'):'Off')}
function renderCallRows(){const L=CALLS.list;
 $('call-rows').innerHTML=L.map((x,i)=>'<div class="crow" data-i="'+i+'"><span class="cn">'+(i+1)+'</span>'+
  '<input class="cname" aria-label="Contact '+(i+1)+' name" placeholder="Name, e.g. Security desk" maxlength="40" value="'+esc(x.name)+'">'+
  '<input class="cnum" aria-label="Contact '+(i+1)+' SIP address or number" placeholder="SIP address or phone number" maxlength="120" value="'+esc(x.target)+'">'+
  '<span class="cbt"><button class="btn sm" data-a="up" aria-label="Move contact '+(i+1)+' up"'+(i?'':' disabled')+'>'+ico('up',14)+'</button><button class="btn sm" data-a="down" aria-label="Move contact '+(i+1)+' down"'+(i<L.length-1?'':' disabled')+'>'+ico('down',14)+'</button><button class="btn sm danger" data-a="del" aria-label="Remove contact '+(i+1)+'">'+ico('trash',14)+'</button></span></div>').join('')||
  '<div class="state"><b>No contacts yet</b><span>Add the people or desk the cabinet should call.</span></div>';
 $('call-count').textContent=L.length+' of '+CALL_MAX;$('call-add').disabled=L.length>=CALL_MAX;$('call-max').textContent=L.length>=CALL_MAX?'The list is full.':'';
 $('call-ring').value=CALLS.ring;$('call-on').checked=CALLS.enabled;callState()}
function readCallRows(){qa('#call-rows .crow').forEach(r=>{const i=+r.dataset.i;CALLS.list[i]={name:r.querySelector('.cname').value.trim(),target:r.querySelector('.cnum').value.trim()}});CALLS.ring=Math.min(Math.max(+$('call-ring').value||30,10),120);CALLS.enabled=$('call-on').checked}
$('call-rows').onclick=e=>{const b=e.target.closest('button[data-a]');if(!b)return;readCallRows();const i=+b.closest('.crow').dataset.i,L=CALLS.list;
 if(b.dataset.a==='del')L.splice(i,1);else{const j=i+(b.dataset.a==='up'?-1:1);if(j<0||j>=L.length)return;[L[i],L[j]]=[L[j],L[i]]}renderCallRows();callMsg('')};
$('call-add').onclick=()=>{readCallRows();if(CALLS.list.length>=CALL_MAX)return;CALLS.list.push({name:'',target:''});renderCallRows();const r=qa('#call-rows .crow').pop();if(r)r.querySelector('.cname').focus()};
function callMsg(t,lvl){const m=$('call-msg');m.className='callmsg'+(lvl?' '+lvl:'');m.textContent=t||''}
$('call-discard').onclick=()=>{callsFromCfg();renderCallRows();callMsg('');toast('Changes discarded.')};
$('call-save').onclick=async()=>{readCallRows();const sent=CALLS.list.filter(x=>x.target);
 let r;try{r=await api('/api/config',{call:{enabled:CALLS.enabled,ring_seconds:CALLS.ring,list:sent}})}catch(e){return callMsg('Could not reach the monitor. Nothing was saved.','critical')}
 if(!r.ok)return callMsg('Could not save the call list.','critical');
 CFG=r.config;$('t-calls').dataset.dirty='';const saved=(CFG.call.list||[]),keep=new Set(saved.map(x=>x.target)),refused=sent.filter(x=>!keep.has(x.target));
 callsFromCfg();renderCallRows();
 if(refused.length)callMsg('Saved. '+refused.length+' entr'+(refused.length>1?'ies were':'y was')+' refused: '+refused.map(x=>(x.name||x.target)+' ('+x.target+')').join(', ')+'. Emergency numbers, short numbers and numbers under 6 digits cannot be used.','warning');
 else{callMsg('Call list saved.','ok');announce('Call list saved.')}toast(refused.length?'Saved, but '+refused.length+' refused.':'Call list saved.')};
async function loadCallLog(){let rows=[];try{rows=await api('/api/events?limit=300&q=CALL_')}catch(e){$('call-log').innerHTML='<tr><td colspan="2" class="muted">Could not load the call log.</td></tr>';return}
 rows=rows.filter(e=>String(e.status).startsWith('CALL_'));
 $('call-log').innerHTML=rows.map(e=>'<tr><td style="white-space:nowrap">'+tm(e.ts)+'</td><td><span class="badge '+esc(e.level)+'">'+esc(titleOf(e.status))+'</span> '+esc(e.message)+'</td></tr>').join('')||'<tr><td colspan="2" class="muted">No calls yet. Every call and button press will be listed here.</td></tr>'}
async function loadCalls(){pageLoading('calls');try{CFG=await api('/api/config');if(!META)META=await api('/api/meta')}catch(e){return pageFail('calls','Could not load the call settings.',loadCalls)}
 pageOK('calls');if(!$('t-calls').dataset.dirty){callsFromCfg();renderCallRows()}loadCallLog()}
$('call-refresh').onclick=()=>{$('t-calls').dataset.dirty='';loadCalls()};
$('t-calls').addEventListener('input',()=>{$('t-calls').dataset.dirty='1'});
