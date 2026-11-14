"use strict";
/* System page. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
/* ---------- system ---------- */
let SYS=null;
async function loadSystem(){if(tab!=='system')return;pageLoading('system');try{SYS=await api('/api/system');pageOK('system');renderSystem()}catch(e){pageFail('system','Could not load the system information.',loadSystem)}clearTimeout(loadSystem.h);loadSystem.h=setTimeout(loadSystem,5000)}
const kv=rows=>rows.filter(r=>r[1]!=null&&r[1]!=='').map(r=>'<tr><td>'+esc(r[0])+'</td><td>'+(r[2]?r[1]:esc(r[1]))+'</td></tr>').join('')||'<tr><td class="muted">No data</td></tr>';
function meter(l,ic,pctv,text,sub,lvl){return'<div class="card meter '+(lvl||'ok')+'"><h2>'+ico(ic,15)+l+'</h2><div class="top"><span class="sr">'+({ok:'OK',warning:'Check',critical:'Problem'}[lvl||'ok'])+': </span><b>'+text+'</b></div><div class="bar"><i style="width:'+Math.max(2,Math.min(100,pctv||0))+'%"></i></div><small>'+(sub||'&nbsp;')+'</small></div>'}
function renderSystem(){if(!SYS||tab!=='system')return;const n=SYS.now||{},m=n.mem,dk=SYS.disk,wf=SYS.wifi,sv=SYS.services,P=n.mon,C=n.cam;
 const lv=c=>{const f=(SYS.checks||[]).find(x=>x.name===c);return f?f.level:'ok'};
 $('s-meters').innerHTML=
  meter('CPU','cpu',n.cpu,n.cpu==null?'-':n.cpu+' %','load '+(n.load?n.load.join(' · '):'-'),n.cpu==null?'':n.cpu>=90?'critical':n.cpu>=70?'warning':'ok')+
  meter('Memory','layers',m&&m.used_pct,m?m.used_pct+' %':'-',m?m.avail_mb+' MB free of '+m.total_mb+' MB'+(m.swap_used_mb?' · swap '+m.swap_used_mb+' MB':''):'',lv('Memory'))+
  meter('Storage','disk',dk&&dk.used_pct,dk?dk.free_gb+' GB free':'-',dk?dk.used_gb+' of '+dk.total_gb+' GB used':'',lv('Storage'))+
  meter('Temperature','temp',n.temp==null?0:(n.temp-30)/55*100,n.temp==null?'-':n.temp+' °C','limit 80 °C',lv('Temperature'))+
  meter('Wi-Fi signal','wifi',n.wifi_dbm==null?0:(n.wifi_dbm+95)/65*100,n.wifi_dbm==null?'-':n.wifi_dbm+' dBm',wf&&wf.ssid||'',lv('Wi-Fi signal'))+
  meter('Power','zap',!SYS.throttled?0:SYS.throttled.raw&1?100:SYS.throttled.raw&0x10000?60:100,SYS.throttled?(SYS.throttled.flags.length?SYS.throttled.flags.length+' warning'+(SYS.throttled.flags.length>1?'s':''):'OK'):'-',SYS.throttled&&SYS.throttled.flags.join(' · ')||'no under-voltage',lv('Power supply'));
 const ch=(SYS.checks||[]).slice().sort((a,b)=>LEVEL_RANK[b.level]-LEVEL_RANK[a.level]),worst=ch.length?ch[0].level:'ok';
 $('s-overall').className='hp '+worst;$('s-overall').textContent={ok:'● All systems healthy',warning:'● Needs attention',critical:'● Problem found'}[worst];
 $('s-checks').innerHTML=ch.map(c=>'<div class="check '+c.level+'">'+ico(c.level==='ok'?'check':c.level==='critical'?'xc':'alert',18)+'<div><span class="sr">'+({ok:'OK',warning:'Check',critical:'Problem',info:'Info'}[c.level]||'')+': </span><b>'+esc(c.name)+'</b> '+esc(c.text)+'</div></div>').join('')||'<p class="muted">No data.</p>';
 const badge=v=>'<span class="badge '+(v==='active'?'ok':'critical')+'">'+esc(v)+'</span>';
 $('s-net').innerHTML=kv([['Wi-Fi network',wf&&wf.ssid],['Signal',wf&&wf.signal],['Speed',wf&&wf.bitrate],['Frequency',wf&&wf.freq],['Pi address (IPv4)',(SYS.addresses||[]).join(', ')],['Tailscale address',(SYS.tailscale||[]).join(', ')||'not connected'],['Host name',SYS.software&&SYS.software.host]]);
 $('s-svc').innerHTML=sv?kv([['Monitor (aed-monitor)',badge(sv['aed-monitor']),1],['Wi-Fi setup mode (aed-setup)',badge(sv['aed-setup']),1],['Wi-Fi watchdog',badge(sv['wifi-watchdog.timer']),1],['Tailscale',badge(sv['tailscaled']),1],['Network Manager',badge(sv['NetworkManager']),1],['SSH',badge(sv['ssh']),1]]):'<tr><td class="muted">Service information is not available here.</td></tr>';
 $('s-proc').innerHTML=kv([['Monitor CPU',P&&P.cpu!=null?P.cpu+' %':null],['Monitor memory',P?P.rss_mb+' MB':null],['Camera program CPU',C&&C.cpu!=null?C.cpu+' %':null],['Camera program memory',C?C.rss_mb+' MB':null],['Frames per second',S?S.fps+' (asked for '+S.target_fps+')':null],['Dropped frames / min',S&&S.system?S.system.dropped:null],['Running for',S?dur(S.uptime):null]]);
 const so=SYS.software||{};$('s-soft').innerHTML=kv([['Monitor version',S&&S.version],['Operating system',so.os],['Kernel',so.kernel],['Python',so.python],['Pillow (images)',so.pillow],['Pi switched on for',SYS.uptime?dur(SYS.uptime):null],['Clock',SYS.ntp_synced==null?null:SYS.ntp_synced?'synchronised':'NOT synchronised']])}
const LEVEL_RANK={ok:0,info:1,warning:2,critical:3};
