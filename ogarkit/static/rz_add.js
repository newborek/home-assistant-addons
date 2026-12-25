(()=>{'use strict';
const lastKey='ogarkit.rzeczownik.lastAddLocation',searchKey='ogarkit.rzeczownik.searchState';
const get=(storage,key)=>{try{return window[storage].getItem(key)}catch(e){return null}};
const put=(storage,key,value)=>{try{window[storage].setItem(key,value)}catch(e){}};
const make=(tag,txt,cls)=>{const e=document.createElement(tag);if(txt!==undefined)e.textContent=txt;if(cls)e.className=cls;return e};
// Use a normal in-flow list instead of the browser's native datalist popup.
for(const picker of document.querySelectorAll('[data-rz-tags]')){
 const form=picker.closest('form'),field=form.elements.namedItem('tags'),
  search=picker.querySelector('[data-rz-tag-search]'),toggle=picker.querySelector('[data-rz-tag-toggle]'),
  panel=picker.querySelector('[data-rz-tag-options]'),list=picker.querySelector('[data-rz-tag-list]'),
  empty=picker.querySelector('[data-rz-tag-empty]'),add=picker.querySelector('[data-rz-tag-add]'),
  status=picker.querySelector('[data-rz-tag-status]');
 const key=value=>value.trim().toLocaleLowerCase('pl');
 const selected=()=>field.value.split(/[,;]/).map(t=>t.trim()).filter(Boolean);
 function update(){
  const query=normalizeSearch(search.value).trim(),current=new Set(selected().map(key));let count=0;
  for(const button of list.querySelectorAll('[data-rz-tag-value]')){
   const tag=button.dataset.rzTagValue;button.hidden=!normalizeSearch(tag).includes(query);
   if(!button.hidden)count++;
   button.setAttribute('aria-pressed',String(current.has(key(tag))));
  }
  empty.hidden=count!==0;
 }
 function setOpen(open){
  panel.hidden=!open;toggle.setAttribute('aria-expanded',String(open));
  toggle.setAttribute('aria-label',open?'Ukryj listę tagów':'Pokaż listę tagów');
  if(open)update();
 }
 function selectTag(tag,remove=false){
  const values=selected(),index=values.findIndex(t=>key(t)===key(tag));
  if(index<0)values.push(tag);else if(remove)values.splice(index,1);
  field.value=values.join(', ');field.dispatchEvent(new Event('input',{bubbles:true}));
  status.textContent=index>=0&&remove?'Usunięto tag: '+tag:'Wybrano tag: '+tag;
  update();
 }
 function option(tag){
  const button=make('button',undefined,'rz-tag-option');
  button.type='button';button.dataset.rzTagValue=tag;button.setAttribute('aria-pressed','false');
  const label=make('span',tag),mark=make('span','✓','rz-tag-selected');mark.setAttribute('aria-hidden','true');
  button.append(label,mark);return button;
 }
 function chooseExisting(tag){
  selectTag(tag,true);
  search.value='';update();
 }
 async function addTag(){
  const tag=search.value.trim();if(!tag){setOpen(true);search.focus();return}
  if(/[,;]/.test(tag)){status.textContent='Wpisz pojedynczy tag lub użyj pola Tagi.';return}
  const existing=[...list.querySelectorAll('[data-rz-tag-value]')].find(b=>key(b.dataset.rzTagValue)===key(tag));
  if(existing){selectTag(existing.dataset.rzTagValue);search.value='';update();return}
  add.disabled=true;status.textContent='Zapisywanie tagu…';
  try{
   const result=await postInline({kind:'tag',name:tag});
   const name=result.name;
   if(![...list.querySelectorAll('[data-rz-tag-value]')].some(b=>key(b.dataset.rzTagValue)===key(name)))list.append(option(name));
   selectTag(name);if(search.value.trim()===tag)search.value='';update();
  }catch(e){status.textContent='Nie udało się dodać tagu. Spróbuj ponownie.'}
  finally{add.disabled=false}
 }
 toggle.addEventListener('click',()=>setOpen(panel.hidden));
 search.addEventListener('focus',()=>setOpen(true));
 search.addEventListener('input',()=>{setOpen(true);update()});
 field.addEventListener('input',update);
 list.addEventListener('click',e=>{const b=e.target.closest('[data-rz-tag-value]');if(b)chooseExisting(b.dataset.rzTagValue)});
 add.addEventListener('click',addTag);
 search.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();if(!add.disabled)addTag()}});
 picker.addEventListener('keydown',e=>{if(e.key==='Escape'&&!panel.hidden){e.preventDefault();e.stopPropagation();setOpen(false);toggle.focus()}});
 document.addEventListener('click',e=>{if(!picker.contains(e.target))setOpen(false)});
 form.addEventListener('og-stage',()=>setOpen(false));
 update();
}
const previousUnit=new WeakMap();
function clearDuplicate(form,restore=true){
 const fields=form.elements,selected=fields.duplicate_item;if(!selected)return;
 if(restore&&selected.value&&previousUnit.has(form))fields.unit.value=previousUnit.get(form);
 selected.value='';fields.unit.readOnly=false;
 form.querySelector('[data-rz-duplicate-status]').hidden=true;
 form.querySelector('[data-rz-save]').textContent='Zapisz';
 form.querySelectorAll('.rz-duplicate-candidate').forEach(e=>e.classList.remove('rz-duplicate-selected'));
 previousUnit.delete(form);
}
window.rzShowDuplicates=(form,matches)=>{
 const results=form.querySelector('[data-og-review-results]');if(!results)return;
 clearDuplicate(form,false);results.replaceChildren();if(!Array.isArray(matches)||!matches.length)return;
 results.append(make('h3','Podobne przedmioty w bazie'),make('small','Sprawdź, czy to ten sam przedmiot. Możesz dodać zapas zamiast tworzyć nową pozycję.'));
 for(const m of matches.slice(0,5)){
  const row=make('article',undefined,'rz-duplicate-candidate');
  row.append(make('strong',m.name),make('small',m.category||'Bez kategorii'));
  for(const l of m.locations||[])row.append(make('small',l.path+' · '+l.qty+' '+m.unit));
  if(!m.locations?.length)row.append(make('small','Brak zapasu'));
  const button=make('button','Dodaj zapas do istniejącego','outline wide');button.type='button';
  button.onclick=()=>{
   if(!form.elements.duplicate_item.value)previousUnit.set(form,form.elements.unit.value);
   form.elements.duplicate_item.value=String(m.id);form.elements.unit.value=m.unit;form.elements.unit.readOnly=true;
   form.querySelector('[data-rz-duplicate-name]').textContent=m.name;
   form.querySelector('[data-rz-duplicate-status]').hidden=false;
   form.querySelector('[data-rz-save]').textContent='Dodaj zapas';
   results.querySelectorAll('.rz-duplicate-candidate').forEach(e=>e.classList.toggle('rz-duplicate-selected',e===row));
  };row.append(button);results.append(row);
 }
};
for(const form of document.querySelectorAll('[data-rz-add]')){
 const dest=form.elements.dest,last=get('localStorage',lastKey);
 if(!form.dataset.rzContext&&!form.dataset.ogError&&last&&[...dest.options].some(o=>o.value===last)){dest.value=last;form.dataset.rzLocationChosen='1'}
 dest.addEventListener('change',()=>{form.dataset.rzLocationChosen='1'});
 form.querySelector('[data-rz-duplicate-clear]')?.addEventListener('click',()=>clearDuplicate(form));
 form.elements.photo?.addEventListener('change',()=>{clearDuplicate(form);form.querySelector('[data-og-review-results]')?.replaceChildren()});
}
const added=document.querySelector('[data-rz-added-location]');
if(added){
 put('localStorage',lastKey,added.dataset.rzAddedLocation);
 const url=new URL(location.href);for(const key of ['added_loc','method','return_loc'])url.searchParams.delete(key);
 history.replaceState(history.state,'',url);
}
const search=document.getElementById('inventory-search');
if(!search)return;
const cat=document.getElementById('rz-filter-category'),loc=document.getElementById('rz-filter-location'),filters=document.getElementById('rz-filters'),toggle=document.getElementById('rz-filter-toggle');
function saveSearch(){put('sessionStorage',searchKey,JSON.stringify({query:search.value,category:cat.value,loc:loc.value,stock:stockMode,open:!filters.hidden,y:window.scrollY}));}
window.addEventListener('pagehide',saveSearch);
document.addEventListener('click',e=>{if(e.target.closest('.rz-inventory-row,.location-match a'))saveSearch()});
const params=new URLSearchParams(location.search);
if(!params.has('q')&&(params.get('restore')==='1'||performance.getEntriesByType('navigation')[0]?.type==='back_forward')){
 try{
  const state=JSON.parse(get('sessionStorage',searchKey));if(state){
   search.value=state.query||'';
   for(const [element,value] of [[cat,state.category],[loc,state.loc]])if([...element.options].some(o=>o.value===value))element.value=value;
   setStockMode(['all','positive','zero'].includes(state.stock)?state.stock:'all');
   filters.hidden=!state.open;toggle.setAttribute('aria-expanded',String(!!state.open));
   requestAnimationFrame(()=>requestAnimationFrame(()=>window.scrollTo(0,Number(state.y)||0)));
  }
 }catch(e){}
}
})();
