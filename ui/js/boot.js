"use strict";
/* Start-up: runs last. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
/* ---------- start ---------- */
(async()=>{hydrate();applyTheme();applyRail();pageLoading('overview');
 qa('canvas.chart,canvas.strip').forEach(c=>{const h=c.closest('.card')&&c.closest('.card').querySelector('h2');c.setAttribute('role','img');c.setAttribute('aria-label',(h?h.textContent.trim():'Status light')+' chart')});
 $('day').setAttribute('aria-label','Status over the last 24 hours');
 try{META=await api('/api/meta');CFG=await api('/api/config')}catch(e){}
 if(META){$('guidebody').innerHTML=Object.entries(META.status).map(([k,v])=>'<div class="row"><b><span class="badge '+v[0]+'">'+esc(v[1])+'</span></b><span>'+esc(v[2])+'</span></div>').join('');$('guide').open=PREF.guide}
 showTab(location.hash.slice(1));poll();})();
