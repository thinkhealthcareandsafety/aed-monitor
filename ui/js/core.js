"use strict";
/* Shared basics: icons, preferences and theme, helpers, API calls, tab switching. (one of the dashboard modules; classic script, loaded in the order given in dashboard.html) */
const $=id=>document.getElementById(id),qa=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
/* ---------- icons (Feather style, 24x24) ---------- */
const ICONS={
 logo:'<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 0 0 0-7.8z"/><path d="M3.5 12h5l1.5-3 3 6 1.5-3h6"/>',
 activity:'<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
 grid:'<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/>',
 trend:'<polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/>',
 server:'<rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><line x1="6" y1="6" x2="6.01" y2="6"/><line x1="6" y1="18" x2="6.01" y2="18"/>',
 list:'<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>',
 image:'<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>',
 sliders:'<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
 target:'<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
 crop:'<path d="M6.13 1L6 16a2 2 0 0 0 2 2h15"/><path d="M1 6.13L16 6a2 2 0 0 1 2 2v15"/>',
 zoom:'<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="11" y1="8" x2="11" y2="14"/><line x1="8" y1="11" x2="14" y2="11"/>',
 video:'<polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2"/>',
 camera:'<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/>',
 bell:'<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
 download:'<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
 refresh:'<polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>',
 power:'<path d="M18.36 6.64a9 9 0 1 1-12.73 0"/><line x1="12" y1="2" x2="12" y2="12"/>',
 cpu:'<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/><line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/><line x1="20" y1="9" x2="23" y2="9"/><line x1="20" y1="14" x2="23" y2="14"/><line x1="1" y1="9" x2="4" y2="9"/><line x1="1" y1="14" x2="4" y2="14"/>',
 layers:'<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
 temp:'<path d="M14 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0z"/>',
 drop:'<path d="M12 2.7s-6.5 7-6.5 11.6a6.5 6.5 0 0 0 13 0C18.5 9.7 12 2.7 12 2.7z"/>',
 wifi:'<path d="M5 12.55a11 11 0 0 1 14.08 0"/><path d="M1.42 9a16 16 0 0 1 21.16 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><line x1="12" y1="20" x2="12.01" y2="20"/>',
 disk:'<line x1="22" y1="12" x2="2" y2="12"/><path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><line x1="6" y1="16" x2="6.01" y2="16"/><line x1="10" y1="16" x2="10.01" y2="16"/>',
 zap:'<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
 clock:'<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
 mic:'<path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/>',
 check:'<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>',
 alert:'<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
 xc:'<circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/>',
 info:'<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
 moon:'<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>',
 sun:'<circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>',
 auto:'<circle cx="12" cy="12" r="10"/><path d="M12 2a10 10 0 0 1 0 20z" fill="currentColor"/>',
 cabinet:'<rect x="4" y="2" width="16" height="20" rx="2"/><line x1="12" y1="2" x2="12" y2="22"/><line x1="8.5" y1="11" x2="8.51" y2="11"/><line x1="15.5" y1="11" x2="15.51" y2="11"/>',
 phone:'<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>',
 menu:'<line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/>',
 chevron:'<polyline points="6 9 12 15 18 9"/>',
 more:'<circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/><circle cx="5" cy="12" r="1"/>',
 plus:'<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
 trash:'<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>',
 up:'<line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/>',
 down:'<line x1="12" y1="5" x2="12" y2="19"/><polyline points="19 12 12 19 5 12"/>',
 shield:'<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/>'};
const ico=(n,s)=>'<i class="ic" aria-hidden="true"'+(s?' style="width:'+s+'px;height:'+s+'px"':'')+'><svg viewBox="0 0 24 24">'+(ICONS[n]||'')+'</svg></i>';
function hydrate(r){qa('i[data-ic]',r||document).forEach(e=>{e.setAttribute('aria-hidden','true');e.innerHTML='<svg viewBox="0 0 24 24">'+(ICONS[e.dataset.ic]||'')+'</svg>';e.removeAttribute('data-ic')})}
/* ---------- preferences (this browser only) ---------- */
let PREF={theme:'auto',refresh:2,hour12:false,guide:false,rail:false};
try{Object.assign(PREF,JSON.parse(localStorage.getItem('aedpref')||'{}'))}catch(e){}
function savePref(){try{localStorage.setItem('aedpref',JSON.stringify(PREF))}catch(e){}}
function applyTheme(){if(PREF.theme==='auto')document.documentElement.removeAttribute('data-theme');else document.documentElement.dataset.theme=PREF.theme;
 const dark=PREF.theme==='dark'||(PREF.theme==='auto'&&matchMedia('(prefers-color-scheme:dark)').matches);
 $('b-theme').innerHTML='<svg viewBox="0 0 24 24">'+ICONS[PREF.theme==='auto'?'auto':dark?'moon':'sun']+'</svg>';$('b-theme').firstChild.style.cssText='width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2';
 setTimeout(redrawAll,50)}
$('b-theme').onclick=()=>{PREF.theme={auto:'dark',dark:'light',light:'auto'}[PREF.theme]||'auto';savePref();applyTheme();toast('Theme: '+PREF.theme)};
/* ---------- helpers ---------- */
const dur=s=>{s=Math.round(s);if(s<60)return s+' s';if(s<3600)return Math.floor(s/60)+' min';if(s<86400)return Math.floor(s/3600)+' h '+Math.floor(s%3600/60)+' min';return Math.floor(s/86400)+' d '+Math.floor(s%86400/3600)+' h'};
const dtf=(t,o)=>new Date(t*1000).toLocaleString([],Object.assign({hour12:PREF.hour12},o));
const tm=t=>dtf(t,{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit'});
const pct=v=>v==null?'-':Math.round(v*100)+'%';
function toast(m){const t=$('toast');t.textContent=m;t.classList.add('show');clearTimeout(t._h);t._h=setTimeout(()=>t.classList.remove('show'),3800)}
async function api(p,body){const o=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-AED':'1'},body:JSON.stringify(body)};
 const r=await fetch(p,o);if(!r.ok&&r.status!==400)throw new Error(r.status);return r.json()}
const cssv=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const LV={ok:'ok',warning:'warning',critical:'critical',info:'info'};
let S=null,CFG=null,META=null,tab='overview';
const lvlOf=st=>META&&META.status[st]?META.status[st][0]:'info';
const EXTRA_TITLES={DOOR_OPEN:'Door opened',DOOR_CLOSED:'Door closed',DOOR_STATE:'Door sensor',DOOROPEN:'Door left open',DOORERR:'Door sensor problem',CALL_START:'Call started',CALL_RINGING:'Call ringing',CALL_ANSWERED:'Call answered',CALL_CLOSED:'Call ended',CALL_REFUSED:'Call refused',CALL_BUTTON:'Button pressed'};
const titleOf=st=>META&&META.status[st]?META.status[st][1]:(EXTRA_TITLES[st]||st);
/* ---------- tabs ---------- */
const TABS=['overview','cabinets','trends','system','events','snaps','calls','settings'];
function showTab(t){if(!TABS.includes(t))t='overview';tab=t;
 qa('#tabs button[data-t]').forEach(b=>{const on=b.dataset.t===t;b.classList.toggle('on',on);if(on)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
 qa('main>section').forEach(s=>s.classList.toggle('hidden',s.id!=='t-'+t));
 if(location.hash!=='#'+t)history.replaceState(null,'','#'+t);window.scrollTo(0,0);
 if(t==='overview'){loadDay();loadRecent();setTimeout(()=>{drawOverlay();drawStrip()},30)}
 if(t==='trends')loadTrends();if(t==='system')loadSystem();if(t==='events')loadEvents(true);if(t==='snaps')loadSnaps();if(t==='settings')loadSettings();
 if(t==='cabinets')renderCabinets();if(t==='calls')loadCalls();
 closeNavSheet();closeCabMenu();}
$('tabs').onclick=e=>{const b=e.target.closest('button[data-t]');if(b)showTab(b.dataset.t)};
document.addEventListener('click',e=>{const g=e.target.closest('[data-go]');if(g)showTab(g.dataset.go)});
addEventListener('hashchange',()=>showTab(location.hash.slice(1)));

/* ---------- page states: loading, error with Retry (every page uses these) ---------- */
function pstate(t){const s=$('t-'+t);let e=s.querySelector(':scope>.pst');if(!e){e=document.createElement('div');e.className='pst';s.insertBefore(e,s.children[1]||null)}return e}
function pageLoading(t){const s=$('t-'+t);if(s.dataset.loaded)return;s.setAttribute('aria-busy','true');
 pstate(t).innerHTML='<div class="card" role="status"><div class="skel" style="height:18px;width:38%"></div><div class="skel" style="height:80px;margin-top:12px"></div><div class="skel" style="height:80px;margin-top:12px"></div><span class="sr">Loading</span></div>'}
function pageOK(t){const s=$('t-'+t);s.dataset.loaded='1';s.removeAttribute('aria-busy');pstate(t).innerHTML=''}
function pageFail(t,msg,retry){const s=$('t-'+t);s.removeAttribute('aria-busy');
 pstate(t).innerHTML='<div class="state error" role="alert"><b>'+esc(msg)+'</b><span class="muted">'+(s.dataset.loaded?'Showing the last data that loaded.':'Nothing to show yet.')+' The monitor may be restarting or the network may be down.</span><button class="btn">Try again</button></div>';
 pstate(t).querySelector('button').onclick=()=>{pageLoading(t);retry()}}
function announce(m){const l=$('live');l.textContent='';setTimeout(()=>l.textContent=m,60)}

/* ---------- console chrome: collapsible menu, cabinet switcher, "More" sheet, action menu ---------- */
function applyRail(){$('shell').classList.toggle('rail-collapsed',!!PREF.rail);$('b-rail').setAttribute('aria-pressed',PREF.rail?'true':'false')}
$('b-rail').onclick=()=>{PREF.rail=!PREF.rail;savePref();applyRail()};
function closeNavSheet(){$('tabs').classList.remove('open');$('navmore').setAttribute('aria-expanded','false')}
$('navmore').onclick=e=>{e.stopPropagation();const o=$('tabs').classList.toggle('open');$('navmore').setAttribute('aria-expanded',o?'true':'false')};
function closeCabMenu(){$('cabmenu').classList.add('hidden');$('cabsw').setAttribute('aria-expanded','false')}
$('cabsw').onclick=e=>{e.stopPropagation();const o=$('cabmenu').classList.toggle('hidden');$('cabsw').setAttribute('aria-expanded',o?'false':'true');if(!o)renderCabMenu()};
function renderCabMenu(){const n=S?S.site.name:'This cabinet';
 $('cabmenu').innerHTML='<div class="gl">Cabinets</div><button class="cabitem on" data-pick><i class="sdot '+(S&&!failures?S.level:'critical')+'"></i><span><b>'+esc(n)+'</b><small>'+esc(S&&S.site.location||'This unit')+'</small></span></button><button class="cabitem all" data-go="cabinets"><i class="ic" data-ic="cabinet" style="width:16px;height:16px"></i><span><b>All cabinets</b><small>Fleet list</small></span></button>';hydrate($('cabmenu'))}
$('cabmenu').onclick=e=>{if(e.target.closest('[data-pick],[data-go]'))closeCabMenu()};
document.addEventListener('click',e=>{if(!e.target.closest('#cabmenu,#cabsw'))closeCabMenu();if(!e.target.closest('#tabs'))closeNavSheet();const m=$('more');if(m&&m.open&&!e.target.closest('#more'))m.open=false});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeCabMenu();closeNavSheet();const m=$('more');if(m)m.open=false}});
$('more').addEventListener('click',e=>{if(e.target.closest('.mitem'))setTimeout(()=>{$('more').open=false},0)});
