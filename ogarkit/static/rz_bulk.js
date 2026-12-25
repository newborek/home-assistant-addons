(()=>{'use strict';
const $=id=>document.getElementById(id), data=JSON.parse($('data').textContent);
const locs=new Map(data.locs.map(l=>[l.id,l.path])), items=new Map(data.items.map(i=>[i.id,i]));
let selected=new Map(), visible=[], rows=[], busy=false;
const initialIds=new Set((new URLSearchParams(location.search).get('items')||'').split(',').filter(x=>/^[1-9]\d*$/.test(x)).slice(0,500).map(Number));
let seedActive=initialIds.size>0;
const norm=s=>String(s||'').toLocaleLowerCase('pl').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ł/g,'l');
const move=()=>$('action').value==='move';
function seedSelection(){selected.clear();if(move()){for(const s of data.stocks)if(initialIds.has(s.item))selected.set(s.item+':'+s.loc,{key:s.item+':'+s.loc,item:s.item,src:s.loc,qty:s.qty});}else{for(const i of data.items)if(initialIds.has(i.id))selected.set(String(i.id),{key:String(i.id),item:i.id});}
 const omitted=[...initialIds].filter(id=>items.has(id)&&!data.stocks.some(s=>s.item===id)).length;const info=$('seed-info');if(info){info.hidden=!seedActive||!move()||!omitted;info.textContent=omitted?'Przedmioty bez zapasu ('+omitted+') nie mogą być przeniesione. Wybierz inną operację, aby je edytować.':'';}}
function el(tag,txt,cls){const node=document.createElement(tag);if(txt!==undefined)node.textContent=txt;if(cls)node.className=cls;return node;}
function status(txt,error=false){$('status').textContent=txt;$('status').className='status '+(error?'error':'ok');}
function update(){const all=visible.every(r=>selected.has(r.key));$('selectAll').checked=visible.length>0&&all;$('selectAll').indeterminate=!all&&visible.some(r=>selected.has(r.key));$('selection').textContent=selected.size+' zaznaczonych / '+visible.length+' widocznych';$('clear').hidden=!selected.size;$('next').disabled=!selected.size||selected.size>500;}
function render(){const q=norm($('search').value).split(/\s+/).filter(Boolean);
 rows=move()?data.stocks.map(s=>({key:s.item+':'+s.loc,item:s.item,src:s.loc,qty:s.qty})):data.items.map(i=>({key:String(i.id),item:i.id}));
 visible=rows.filter(r=>{const i=items.get(r.item);return i&&(!move()||!$('source').value||String(r.src)===$('source').value)&&q.every(w=>norm([i.name,i.category,i.tags,locs.get(r.src)].join(' ')).includes(w));}).sort((a,b)=>items.get(a.item).name.localeCompare(items.get(b.item).name,'pl'));
 $('list').replaceChildren();for(const r of visible){const i=items.get(r.item), row=el('label',undefined,'itemline'), check=el('input');check.type='checkbox';check.checked=selected.has(r.key);check.onchange=()=>{seedActive=false;const info=$('seed-info');if(info)info.hidden=true;if(check.checked)selected.set(r.key,{...r});else selected.delete(r.key);update();};const body=el('span',undefined,'grow');body.append(el('strong',i.name),el('small',move()?(locs.get(r.src)||'')+' · '+(i.category||''):i.category));row.append(check,body);if(move())row.append(el('span',r.qty+' '+i.unit));$('list').append(row);}
 if(!visible.length)$('list').append(el('p','Brak pasujących przedmiotów.'));update();}
 $('action').onchange=()=>{if(!seedActive&&selected.size&&!confirm('Zmiana operacji wyczyści zaznaczenie. Kontynuować?')){$('action').value=$('action').dataset.previous;return;}$('action').dataset.previous=$('action').value;if(seedActive)seedSelection();else selected.clear();$('source-wrap').hidden=!move();render();};
 $('action').dataset.previous=$('action').value;
 $('source').onchange=render;$('search').oninput=render;
 $('clear').onclick=()=>{seedActive=false;if($('seed-info'))$('seed-info').hidden=true;selected.clear();render();};
 $('selectAll').onchange=()=>{seedActive=false;if($('seed-info'))$('seed-info').hidden=true;for(const r of visible){if($('selectAll').checked){if(!selected.has(r.key))selected.set(r.key,{...r});}else selected.delete(r.key);}render();};
 function showConfirm(){const action=$('action').value;$('confirm-panel').hidden=false;$('next').hidden=true;$('action').disabled=true;$('source').disabled=true;$('search').disabled=true;$('selectAll').disabled=true;$('clear').disabled=true;$('list').querySelectorAll('input').forEach(x=>x.disabled=true);
 $('destination-wrap').hidden=!move();$('value-wrap').hidden=!['category','tag_add','tag_remove'].includes(action);
 $('value-label').textContent=action==='category'?'Nowa kategoria (puste = bez kategorii)':'Tag';
 $('suggestions').replaceChildren(...(action==='category'?data.cats:data.tags).map(v=>{const o=el('option');o.value=v;return o;}));
 $('summary').textContent='Wybrane pozycje: '+selected.size+'. Zmiany zostaną zapisane razem albo żadna.';
 renderAmounts();$('confirm-panel').scrollIntoView({behavior:'smooth',block:'start'});}
 function renderAmounts(){ $('amounts').replaceChildren();if(!move())return;
 for(const r of selected.values()){const i=items.get(r.item),row=el('div',undefined,'itemline'),body=el('div',undefined,'grow'),amount=el('div',undefined,'amount'),input=el('input');body.append(el('strong',i.name),el('small',locs.get(r.src)+' · dostępne: '+(data.stocks.find(s=>s.item===r.item&&s.loc===r.src).qty)+' '+i.unit));input.type='number';input.step='any';input.min='0.000001';input.max=data.stocks.find(s=>s.item===r.item&&s.loc===r.src).qty;input.value=r.qty;input.setAttribute('aria-label','Ilość: '+i.name);input.oninput=()=>{r.qty=input.value;};amount.append(input);row.append(body,amount);$('amounts').append(row);}}
 $('full').onclick=()=>{for(const r of selected.values())r.qty=data.stocks.find(s=>s.item===r.item&&s.loc===r.src).qty;renderAmounts();};
 $('next').onclick=showConfirm;
 $('back').onclick=()=>{if(busy)return;$('confirm-panel').hidden=true;$('next').hidden=false;for(const id of ['action','source','search','selectAll','clear'])$(id).disabled=false;render();};
 $('submit').onclick=async()=>{if(busy)return;const payload={action:$('action').value,rows:[...selected.values()],dest:$('destination').value,value:$('value').value};
 if(move()&&(!payload.dest||payload.rows.some(r=>String(r.src)===payload.dest||!Number.isFinite(Number(r.qty))||Number(r.qty)<=0||Number(r.qty)>data.stocks.find(s=>s.item===r.item&&s.loc===r.src).qty))){status('Wybierz inne miejsce docelowe i popraw ilości.',true);return;}
 if(payload.action.startsWith('tag')&&!payload.value.trim()){status('Podaj tag.',true);return;}
 if(!confirm('Zapisać operację dla '+selected.size+' pozycji?'))return;
 busy=true;$('submit').disabled=true;$('back').disabled=true;status('Zapisywanie…');
 try{const res=await fetch('bulk',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}),j=await res.json();if(!res.ok)throw Error(j.error||'Błąd zapisu');status('Zapisano '+j.count+' pozycji.');$('confirm-panel').hidden=true;$('list').replaceChildren();$('next').hidden=true;const back=el('a','Odśwież listę','btn wide');back.href=location.href;$('status').after(back);}
 catch(e){status(e.message||'Nie udało się zapisać',true);$('submit').disabled=false;$('back').disabled=false;busy=false;}};
 const moveLocation=$('move-location');if(moveLocation)moveLocation.onclick=async()=>{if(!confirm('Przenieść lokalizację wraz z całą zawartością?'))return;moveLocation.disabled=true;const out=$('location-status');out.textContent='Zapisywanie…';try{const res=await fetch('bulk/location',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({loc:moveLocation.dataset.loc,parent:$('new-parent').value})}),j=await res.json();if(!res.ok)throw Error(j.error||'Błąd zapisu');out.textContent='Przeniesiono: '+j.path;location.href='./?tab=locations&loc='+encodeURIComponent(moveLocation.dataset.loc);}catch(e){out.textContent=e.message;moveLocation.disabled=false;}};
 if(seedActive){if(!data.stocks.some(s=>initialIds.has(s.item))){$('action').value='category';$('action').dataset.previous='category';$('source-wrap').hidden=true;}seedSelection();}
 render();
})();
