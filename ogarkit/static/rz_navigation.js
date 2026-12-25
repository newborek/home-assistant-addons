(()=>{'use strict';
const buttons=[...document.querySelectorAll('[data-rz-menu]')];
const html=document.documentElement,positionKey='ogarkit.rzeczownik.navPosition';
const validPosition=p=>['top','bottom','both'].includes(p);
const bottomBar=document.querySelector('[data-rz-nav-bar=bottom]'),topBar=document.querySelector('[data-rz-nav-bar=top]');
const positionInputs=[...document.querySelectorAll('input[name=rz-nav-position]')],positionStatus=document.getElementById('rz-position-status');
function closeMenus(focus=false){for(const b of buttons){const open=b.getAttribute('aria-expanded')==='true';b.setAttribute('aria-expanded','false');const p=document.getElementById(b.dataset.rzMenu);if(p){p.hidden=true;p.style.removeProperty('max-height');}if(open&&focus)b.focus();}}
function measureBottom(){const height=bottomBar?.getBoundingClientRect().height||0;if(height>0)html.style.setProperty('--rz-bottom-space',Math.ceil(height)+'px');else html.style.removeProperty('--rz-bottom-space');}
function fitMenu(panel,bar){if(panel.hidden||!bar)return;const rect=bar.getBoundingClientRect(),topRect=topBar?.getBoundingClientRect(),bottomRect=bottomBar?.getBoundingClientRect();const viewHeight=html.clientHeight||window.innerHeight;let available=bar===bottomBar?rect.top:Math.min(viewHeight,bottomRect?.height?bottomRect.top:viewHeight)-rect.bottom;if(bar===bottomBar&&topRect?.height&&topRect.bottom>0&&topRect.bottom<rect.top)available-=topRect.bottom;panel.style.maxHeight=Math.max(100,Math.min(510,available-8))+'px';}
function fitOpenMenus(){measureBottom();for(const b of buttons){if(b.getAttribute('aria-expanded')==='true')fitMenu(document.getElementById(b.dataset.rzMenu),b.closest('.rz-nav-sticky'));}}
function applyPosition(p,persist=false){p=validPosition(p)?p:'top';closeMenus();html.dataset.rzNavPosition=p;for(const input of positionInputs)input.checked=input.value===p;
 if(persist){let saved=true;try{localStorage.setItem(positionKey,p);}catch(e){saved=false;}if(positionStatus)positionStatus.textContent=saved?'Zapisano ustawienie na tym urządzeniu.':'Zmieniono układ. Przeglądarka nie pozwala zapisać ustawienia.';}
 measureBottom();}
let initial=html.dataset.rzNavPosition||'top';try{const saved=localStorage.getItem(positionKey);if(validPosition(saved))initial=saved;}catch(e){}
applyPosition(initial);
for(const input of positionInputs)input.addEventListener('change',()=>{if(input.checked)applyPosition(input.value,true);});
window.addEventListener('storage',e=>{if(e.key===positionKey||e.key===null)applyPosition(e.newValue);});
window.addEventListener('resize',fitOpenMenus);
if(window.ResizeObserver&&bottomBar)new ResizeObserver(fitOpenMenus).observe(bottomBar);
for(const b of buttons)b.addEventListener('click',e=>{const panel=document.getElementById(b.dataset.rzMenu);if(!panel)return;e.preventDefault();const open=panel.hidden;closeMenus();if(open){panel.hidden=false;b.setAttribute('aria-expanded','true');fitMenu(panel,b.closest('.rz-nav-sticky'));}});
document.addEventListener('click',e=>{if(e.target.closest('[data-rz-close]')){closeMenus(true);return;}if(!e.target.closest('.rz-nav-sticky'))closeMenus();});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeMenus(true);});
window.addEventListener('pagehide',()=>closeMenus());
document.querySelectorAll('[data-rz-toggle]').forEach(b=>b.addEventListener('click',()=>{const p=document.getElementById(b.dataset.rzToggle);if(!p)return;p.hidden=!p.hidden;b.setAttribute('aria-expanded',String(!p.hidden));}));
document.querySelectorAll('[data-rz-manage]').forEach(b=>b.addEventListener('click',()=>{const p=document.getElementById(b.dataset.rzManage);if(!p)return;p.open=true;p.scrollIntoView({block:'start',behavior:'smooth'});p.querySelector('summary')?.focus({preventScroll:true});}));
// Settings are shared by all Rzeczownik views on this browser.
function setupPreference(key,inputName,statusId,values,apply){
 const inputs=[...document.querySelectorAll('input[name="'+inputName+'"]')],status=document.getElementById(statusId);
 function update(value,persist=false){
  if(!values.includes(value))value=values[0];apply(value);
  for(const input of inputs)input.checked=input.value===value;
  if(persist){let saved=true;try{localStorage.setItem(key,value)}catch(e){saved=false}if(status)status.textContent=saved?'Zapisano ustawienie na tym urządzeniu.':'Zmieniono ustawienie, ale przeglądarka nie pozwala go zapisać.';fitOpenMenus()}
 }
 let value;try{value=localStorage.getItem(key)}catch(e){}update(value);
 for(const input of inputs)input.addEventListener('change',()=>{if(input.checked)update(input.value,true)});
 window.addEventListener('storage',e=>{if(e.key===key||e.key===null)update(e.newValue)});
}
setupPreference('ogarkit.rzeczownik.locationView','rz-location-view','rz-location-view-status',['icons','photos'],v=>{html.dataset.rzLocationView=v});
setupPreference('ogarkit.rzeczownik.preferredAdd','rz-preferred-add','rz-preferred-status',['none','photo','manual','voice','batch'],v=>{
 document.querySelectorAll('[data-rz-preferred-group]').forEach(e=>e.hidden=v==='none');
 document.querySelectorAll('[data-rz-preferred]').forEach(e=>e.hidden=e.dataset.rzPreferred!==v);
});
const main=document.getElementById('inventory-search');
if(!main)return;
const select=document.getElementById('rz-select'),all=document.getElementById('rz-select-all'),toolbar=document.getElementById('rz-select-tools'),bar=document.getElementById('rz-selection-bar'),next=document.getElementById('rz-selected-next'),count=document.getElementById('rz-selection-count');
if(!select||!all||!toolbar||!bar||!next||!count)return;
const rows=[...document.querySelectorAll('.inventory-card[data-item]')],selected=new Set();
let active=false;
const visible=()=>rows.filter(r=>!r.hidden);
function refresh(){
 const v=visible();for(const r of rows){const box=r.querySelector('.rz-select-checkbox');box.hidden=!active;box.checked=selected.has(r.dataset.item);r.classList.toggle('rz-selected',box.checked);}
 all.checked=v.length>0&&v.every(r=>selected.has(r.dataset.item));all.indeterminate=!all.checked&&v.some(r=>selected.has(r.dataset.item));
 count.textContent='Zaznaczono: '+selected.size;next.textContent='Operacje zbiorcze ('+selected.size+')';next.disabled=!selected.size||selected.size>500;
}
function setActive(on){active=on;select.setAttribute('aria-pressed',String(on));select.querySelector('[data-select-label]').textContent=on?'Anuluj':'Zaznacz';toolbar.hidden=!on;bar.hidden=!on;if(!on)selected.clear();refresh();}
select.addEventListener('click',()=>setActive(!active));
all.addEventListener('change',()=>{for(const r of visible()){if(all.checked)selected.add(r.dataset.item);else selected.delete(r.dataset.item);}refresh();});
for(const r of rows){
 const box=r.querySelector('.rz-select-checkbox'),link=r.querySelector('.rz-inventory-row');
 box.addEventListener('click',e=>e.stopPropagation());
 box.addEventListener('change',()=>{if(box.checked)selected.add(r.dataset.item);else selected.delete(r.dataset.item);refresh();});
 link.addEventListener('click',e=>{if(!active)return;e.preventDefault();if(selected.has(r.dataset.item))selected.delete(r.dataset.item);else selected.add(r.dataset.item);refresh();});
}
next.addEventListener('click',()=>{if(selected.size&&selected.size<=500)location.href='bulk?items='+encodeURIComponent([...selected].join(','));});
document.addEventListener('rz-filtered',refresh);
setActive(false);
})();
