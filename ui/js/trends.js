"use strict";
/* Trends page. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
/* ---------- trends ---------- */
let TH=24,TD=null;
$('range').onclick=e=>{const b=e.target.closest('button');if(!b)return;TH=+b.dataset.h;qa('#range button').forEach(x=>x.classList.toggle('on',x===b));loadTrends()};$('b-trefresh').onclick=()=>loadTrends();
function repLinks(){const d=Math.max(1,Math.ceil(TH/24));$('b-rep').href='/api/report?days='+d;$('b-repcsv').href='/api/report.csv?days='+d}
async function loadTrends(){if(tab!=='trends')return;repLinks();pageLoading('trends');try{TD=await api('/api/trends?hours='+TH);pageOK('trends');drawTrends()}catch(e){pageFail('trends','Could not load the trends.',loadTrends)}clearTimeout(loadTrends.h);loadTrends.h=setTimeout(loadTrends,60000)}
function drawTrends(){if(!TD||tab!=='trends')return;const T=TD,t0=T.since,t1=T.now,b=T.bucket,s=T.summary;
 const tile=(l,v,sub,lvl,ic)=>'<div class="kpi '+(lvl||'')+'"><div class="kt">'+ico(ic,15)+l+'</div><div class="kv">'+v+'</div><div class="ks">'+(sub||'')+'</div></div>';
 $('tsum').innerHTML=tile('Ready share',s.ready_pct==null?'-':s.ready_pct+' %','of the time in this period',s.ready_pct==null?'':s.ready_pct>=98?'ok':s.ready_pct>=90?'warning':'critical','check')+
  tile('Problem time',dur(s.problem_min*60),s.outages+' problem period'+(s.outages===1?'':'s')+(s.longest_outage_min?' · longest '+dur(s.longest_outage_min*60):''),s.problem_min?'critical':'ok','alert')+
  tile('Incidents',s.incidents,'critical events logged',s.incidents?'warning':'ok','bell')+
  tile('Monitoring coverage',s.coverage_pct==null?'-':s.coverage_pct+' %',s.monitor_down_min?'monitor was off for '+dur(s.monitor_down_min*60):'no gaps',s.coverage_pct!=null&&s.coverage_pct<95?'warning':'ok','activity')+
  tile('Flashes',(n=>n>=10000?(n/1000).toFixed(1)+'k':n)(s.flashes_green)+' / '+s.flashes_red,'green / red flashes in this period','','zap')+
  tile('Average period',s.avg_period==null?'-':s.avg_period+' s','between green flashes','','clock');
 statusBars($('c-status'),T.status,b,t0,t1);
 const col=cssv;plot($('c-ready'),{t0,t1,bucket:b,yMin:0,yMax:100,fmt:v=>Math.round(v)+'%',series:[{name:'Ready',type:'bar',color:p=>cssv(p[1]>=95?'--ok':p[1]>=50?'--warning':'--critical'),pts:T.status.map(r=>[r[0],r[2]?100*r[3]/r[2]:null])}]});
 plot($('c-period'),{t0,t1,bucket:b,yMin:0,dec:1,unit:' s',lines:[{y:CFG?CFG.detection.period_max:10,color:'--warning'}],series:[{name:'Flash period',color:'--accent',pts:T.flash.map(r=>[r[0],r[3]])}]});
 $('h-flashes').textContent='Flashes per '+dur(b);plot($('c-flashes'),{t0,t1,bucket:b,yMin:0,series:[{name:'Green',color:'--ok',pts:T.flash.map(r=>[r[0],r[1]])},{name:'Red',color:'--critical',pts:T.flash.map(r=>[r[0],r[2]])}]});
 const sp=i=>T.sys.map(r=>[r[0],r[i]]);
 plot($('c-cpu'),{t0,t1,bucket:b,yMin:0,yMax:100,fmt:v=>Math.round(v)+'%',lines:[{y:90,color:'--critical'}],series:[{name:'Whole Pi',color:'--accent',pts:sp(2)},{name:'Monitor',color:'#A78BFA',pts:sp(8)}]});
 plot($('c-load'),{t0,t1,bucket:b,yMin:0,dec:1,lines:[{y:2,color:'--warning'}],series:[{name:'Load',color:'--accent',pts:sp(1)}]});
 const cp=i=>(T.climate||[]).map(r=>[r[0],r[i]]),cOn=!!(CFG&&CFG.climate&&CFG.climate.enabled)||(T.climate||[]).length>0,cL=CFG&&CFG.climate?CFG.climate:null;
 $('tc-clim').classList.toggle('hidden',!cOn);$('tc-hum').classList.toggle('hidden',!cOn);
 if(cOn){plot($('c-ctemp'),{t0,t1,bucket:b,dec:1,unit:' °C',lines:cL?[{y:cL.temp_high_warn,color:'--warning'},{y:cL.temp_high_crit,color:'--critical'},{y:cL.temp_low_warn,color:'--warning'},{y:cL.temp_low_crit,color:'--critical'}]:[],
   series:[{name:'Lowest',color:'--muted',pts:cp(2)},{name:'Highest',color:'--muted',pts:cp(3)},{name:'Average',color:'--accent',pts:cp(1)}]});
  plot($('c-chum'),{t0,t1,bucket:b,yMin:0,yMax:100,fmt:v=>Math.round(v)+'%',unit:' %',dec:0,lines:cL?[{y:cL.hum_high_warn,color:'--warning'},{y:cL.hum_high_crit,color:'--critical'}]:[],
   series:[{name:'Lowest',color:'--muted',pts:cp(5)},{name:'Highest',color:'--muted',pts:cp(6)},{name:'Average',color:'--info',pts:cp(4)}]});
  $('c-cnone').textContent=(T.climate||[]).length?'':'No readings yet.'}
 plot($('c-temp'),{t0,t1,bucket:b,dec:0,unit:' °C',lines:[{y:70,color:'--warning'},{y:80,color:'--critical'}],series:[{name:'Temperature',color:'--warning',pts:sp(4)}]});
 plot($('c-mem'),{t0,t1,bucket:b,yMin:0,yMax:100,fmt:v=>Math.round(v)+'%',lines:[{y:90,color:'--warning'}],series:[{name:'Memory used',color:'--info',pts:sp(3)}]});
 plot($('c-wifi'),{t0,t1,bucket:b,yMin:-100,yMax:-30,unit:' dBm',lines:[{y:-70,color:'--warning'},{y:-80,color:'--critical'}],series:[{name:'Signal',color:'--ok',pts:sp(5)}]});
 plot($('c-fps'),{t0,t1,bucket:b,yMin:0,dec:1,lines:CFG?[{y:CFG.camera.fps,color:'--muted'}]:[],series:[{name:'Frames per second',color:'--accent',pts:sp(6)}]});
 $('daily').innerHTML=T.daily.slice().reverse().map(d=>{const tot=d.total||1,seg=(n,c)=>n?'<i style="display:inline-block;height:100%;width:'+(100*n/tot)+'%;background:var(--'+c+')" title="'+dur(n*60)+' '+c+'"></i>':'';
  return '<tr><td>'+esc(d.d)+'</td><td><div style="height:11px;border-radius:6px;overflow:hidden;background:var(--panel2);display:flex">'+seg(d.ready,'ok')+seg(d.warning,'warning')+seg(d.critical,'critical')+seg(d.info,'info')+'</div></td><td>'+Math.round(100*d.ready/tot)+'%</td><td>'+(d.critical?dur(d.critical*60):'-')+'</td><td>'+dur(d.total*60)+'</td></tr>'}).join('')||'<tr><td colspan="5" class="muted">No history yet.</td></tr>'}
