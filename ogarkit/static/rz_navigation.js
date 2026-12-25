(()=>{'use strict';
const buttons=[...document.querySelectorAll('[data-rz-menu]')];
function closeMenus(focus=false){for(const b of buttons){const open=b.getAttribute('aria-expanded')==='true';b.setAttribute('aria-expanded','false');const p=document.getElementById(b.dataset.rzMenu);if(p)p.hidden=true;if(open&&focus)b.focus();}}
for(const b of buttons)b.addEventListener('click',e=>{const panel=document.getElementById(b.dataset.rzMenu);if(!panel)return;e.preventDefault();const open=panel.hidden;closeMenus();if(open){panel.hidden=false;b.setAttribute('aria-expanded','true');}});
document.addEventListener('click',e=>{if(e.target.closest('[data-rz-close]')){closeMenus(true);return;}if(!e.target.closest('.rz-nav-sticky'))closeMenus();});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeMenus(true);});
window.addEventListener('pagehide',()=>closeMenus());
document.querySelectorAll('[data-rz-toggle]').forEach(b=>b.addEventListener('click',()=>{const p=document.getElementById(b.dataset.rzToggle);if(!p)return;p.hidden=!p.hidden;b.setAttribute('aria-expanded',String(!p.hidden));}));
document.querySelectorAll('[data-rz-manage]').forEach(b=>b.addEventListener('click',()=>{const p=document.getElementById(b.dataset.rzManage);if(!p)return;p.open=true;p.scrollIntoView({block:'start',behavior:'smooth'});p.querySelector('summary')?.focus({preventScroll:true});}));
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
