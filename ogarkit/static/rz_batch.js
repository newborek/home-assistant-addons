(()=>{'use strict';
const $=id=>document.getElementById(id);
function el(tag,txt,cls){const node=document.createElement(tag);if(txt!==undefined)node.textContent=txt;if(cls)node.className=cls;return node;}
function status(txt,error=false){$('status').textContent=txt;$('status').className='status '+(error?'error':'ok');}
async function request(url,body){const opts={method:'POST',body};if(!(body instanceof FormData)){opts.headers={'Content-Type':'application/json'};opts.body=JSON.stringify(body);}const r=await fetch(url,opts);let j;try{j=await r.json();}catch(e){throw Error('Nieprawidłowa odpowiedź serwera (HTTP '+r.status+')');}if(!r.ok)throw Error(j.error||'Błąd serwera');return j;}
const form=$('analyze-form'),lastKey='ogarkit.rzeczownik.lastAddLocation';
if(form?.elements.loc&&!form.elements.loc.value){try{const last=localStorage.getItem(lastKey);if(last&&[...form.elements.loc.options].some(o=>o.value===last))form.elements.loc.value=last}catch(e){}}
if(form)form.onsubmit=async e=>{e.preventDefault();$('analyze').disabled=true;status('Rozpoznawanie zdjęcia…');try{const j=await request('batch/analyze',new FormData(form));location.href='?session='+encodeURIComponent(j.session)+(j.invalid?'&invalid='+j.invalid:'');}catch(e){status(e.message,true);$('analyze').disabled=false;}};
if(!$('data'))return;
const data=JSON.parse($('data').textContent), sid=data.session.id, draft=data.session.draft;
let revision=data.session.revision, index=Math.max(0,draft.findIndex(r=>r.state==='pending')), dirty=false, busy=false, drawing=null;
const invalid=new URLSearchParams(location.search).get('invalid');if(invalid)$('help').textContent+=' AI zwróciło '+invalid+' nieprawidłowych ramek; koniecznie popraw ich położenie.';
const fields=['name','category','tags','note','unit','qty','loc','existing','shared'];
const current=()=>draft[index];
const totalBoxes=()=>draft.reduce((n,r)=>n+r.boxes.length,0);
function cancelApproval(r){r.state='pending';dirty=true;}
function list(){const done=draft.filter(r=>r.state!=='pending').length,approved=draft.filter(r=>r.state==='ok').length;
 $('progress-label').textContent=done+' / '+draft.length+' sprawdzonych · '+approved+' zatwierdzonych';
 $('progress').style.width=(draft.length?100*done/draft.length:0)+'%';
 $('batch-list').replaceChildren();draft.forEach((r,i)=>{const b=el('button',undefined,i===index?'':'outline');b.type='button';b.append(el('span',r.state==='ok'?'✓':r.state==='skip'?'–':'○','badge'),el('span',(i+1)+'. '+(r.name||'Nowy przedmiot')+' · '+r.qty,'grow'));b.onclick=()=>navigate(i);$('batch-list').append(b);});
 $('commit').disabled=busy||!approved||done!==draft.length;$('save').disabled=busy||!dirty;$('discard').disabled=busy;$('add').disabled=busy||draft.length>=60||totalBoxes()>=60;}
function sync(){const r=current();if(!r)return;for(const k of fields){const node=$(k);let v=node.type==='checkbox'?node.checked:node.value;if(k==='loc'||k==='existing')v=v?Number(v):null;if(k==='qty')v=String(v);if(String(r[k]??'')!==String(v??'')){r[k]=v;cancelApproval(r);}}}
function show(){list();const r=current();$('editor').hidden=!r;if(!r)return;
 $('heading').textContent='Pozycja '+(index+1)+' z '+draft.length;$('box-warning').textContent=r.warning||'';$('box-warning').hidden=!r.warning;
 for(const k of fields){const node=$(k);if(node.type==='checkbox')node.checked=Boolean(r[k]);else node.value=r[k]??'';}
 $('new-fields').hidden=!!r.existing;$('prev').disabled=index===0||busy;$('next').disabled=index===draft.length-1||busy;
 $('skip').textContent=r.state==='skip'?'Pominięta':'Pomiń';$('approve').textContent=r.state==='ok'?'✓ Zatwierdzona':'Zatwierdź pozycję';
 $('suggestions').replaceChildren();
 $('merge').replaceChildren(new Option('Wybierz grupę…',''),...draft.map((g,i)=>i===index?null:new Option((i+1)+'. '+(g.name||'Nowy przedmiot'),String(i))).filter(Boolean));$('merge-button').disabled=draft.length<2;
 draw();}
function draw(temp){const r=current();if(!r)return;
 const svg=$('overlay');svg.replaceChildren();
 function rect(b,color,width,fill='none'){const [y1,x1,y2,x2]=b,n=document.createElementNS('http://www.w3.org/2000/svg','rect');for(const [k,v] of Object.entries({x:x1,y:y1,width:x2-x1,height:y2-y1,fill,stroke:color,'stroke-width':width,'vector-effect':'non-scaling-stroke'}))n.setAttribute(k,v);svg.append(n);}
 for(const [gi,g] of draft.entries()){for(const [bi,b] of g.boxes.entries()){if(gi===index&&bi===r.representative)continue;rect(b,gi===index?'#ffb300':'#19b45a',1.5);}}
 const active=temp||r.boxes[r.representative];rect(active,'#ff2020',3,'#ff202014');
 $('box-count').textContent=(r.representative+1)+' / '+r.boxes.length;
 $('box-prev').disabled=r.boxes.length<2;$('box-next').disabled=r.boxes.length<2;$('split').disabled=r.boxes.length<2||draft.length>=60;$('remove-box').disabled=r.boxes.length<2;$('add-box').disabled=totalBoxes()>=60;
 if(!temp){['y1','x1','y2','x2'].forEach((k,i)=>$(k).value=Math.round(active[i]));crop(active);}
}
function crop(b){const img=$('source-photo');if(!img.complete||!img.naturalWidth)return;const [y1,x1,y2,x2]=b,px=(x2-x1)*.08,py=(y2-y1)*.08;
 const x=Math.floor(Math.max(0,x1-px)*img.naturalWidth/1000),y=Math.floor(Math.max(0,y1-py)*img.naturalHeight/1000);
 const w=Math.ceil(Math.min(1000,x2+px)*img.naturalWidth/1000)-x,h=Math.ceil(Math.min(1000,y2+py)*img.naturalHeight/1000)-y;
 const c=$('cropPreview'),scale=Math.min(1,360/w,180/h);c.width=Math.max(1,Math.round(w*scale));c.height=Math.max(1,Math.round(h*scale));c.getContext('2d').drawImage(img,x,y,w,h,0,0,c.width,c.height);}
 $('source-photo').onload=()=>draw();
 function changeBox(b){if(!b.every(v=>Number.isFinite(v)&&v>=0&&v<=1000)||b[2]-b[0]<5||b[3]-b[1]<5){status('Ramka musi mieć prawidłowe wymiary.',true);return;}const r=current();r.boxes[r.representative]=b;cancelApproval(r);draw();list();}
 function point(e){const b=$('photo-wrap').getBoundingClientRect();return [Math.max(0,Math.min(1000,(e.clientY-b.top)*1000/b.height)),Math.max(0,Math.min(1000,(e.clientX-b.left)*1000/b.width))];}
 function bounds(a,b){return [Math.round(Math.min(a[0],b[0])),Math.round(Math.min(a[1],b[1])),Math.round(Math.max(a[0],b[0])),Math.round(Math.max(a[1],b[1]))];}
 const photo=$('photo-wrap');
 photo.onpointerdown=e=>{if(busy||!current())return;photo.setPointerCapture(e.pointerId);drawing={id:e.pointerId,start:point(e)};};
 photo.onpointermove=e=>{if(drawing?.id===e.pointerId)draw(bounds(drawing.start,point(e)));};
 photo.onpointerup=e=>{if(drawing?.id!==e.pointerId)return;const p=point(e),b=bounds(drawing.start,p);drawing=null;if(b[2]-b[0]>=5&&b[3]-b[1]>=5)changeBox(b);else{
 const r=current(),matches=r.boxes.map((box,i)=>({box,i})).filter(({box:[y1,x1,y2,x2]})=>p[0]>=y1&&p[0]<=y2&&p[1]>=x1&&p[1]<=x2).sort((a,b)=>(a.box[2]-a.box[0])*(a.box[3]-a.box[1])-(b.box[2]-b.box[0])*(b.box[3]-b.box[1]));
 if(matches.length&&r.representative!==matches[0].i){r.representative=matches[0].i;cancelApproval(r);}draw();list();}};
 photo.onpointercancel=()=>{drawing=null;draw();};
 $('set-box').onclick=()=>changeBox(['y1','x1','y2','x2'].map(k=>Number($(k).value)));
 function pickBox(delta){const r=current();r.representative=(r.representative+delta+r.boxes.length)%r.boxes.length;cancelApproval(r);draw();list();}
 $('box-prev').onclick=()=>pickBox(-1);$('box-next').onclick=()=>pickBox(1);
 fields.forEach(k=>$(k).oninput=()=>{sync();$('new-fields').hidden=!!current().existing;list();$('approve').textContent=current().state==='ok'?'✓ Zatwierdzona':'Zatwierdź pozycję';$('skip').textContent=current().state==='skip'?'Pominięta':'Pomiń';});
 function resizeGroup(r){r.qty=String(r.boxes.length);r.representative=Math.min(r.representative,r.boxes.length-1);cancelApproval(r);}
 $('split').onclick=()=>{sync();const r=current();if(r.boxes.length<2||draft.length>=60)return;const b=r.boxes.splice(r.representative,1)[0];const clone={...r,boxes:[b],representative:0,qty:'1',existing:null,state:'pending'};resizeGroup(r);draft.splice(index+1,0,clone);show();};
 $('add-box').onclick=()=>{sync();const r=current();if(totalBoxes()>=60)return;r.boxes.push([200,200,800,800]);r.representative=r.boxes.length-1;resizeGroup(r);show();};
 $('remove-box').onclick=()=>{sync();const r=current();if(r.boxes.length<2||!confirm('Usunąć wybraną ramkę z grupy?'))return;r.boxes.splice(r.representative,1);resizeGroup(r);show();};
 $('merge-button').onclick=()=>{sync();if($('merge').value==='')return;const target=Number($('merge').value),r=current(),other=draft[target];if(!other||target===index)return;if(!confirm('Połączyć ramki? Pozostaną dane bieżącej pozycji, a ilość zostanie przeliczona wg ramek.'))return;r.boxes.push(...other.boxes);resizeGroup(r);draft.splice(target,1);if(target<index)index--;show();};
 $('add').onclick=()=>{sync();if(totalBoxes()>=60||draft.length>=60)return;const loc=current()?.loc??null;draft.push({name:'',category:'',tags:'',note:'',unit:'szt.',qty:'1',loc,existing:null,shared:false,boxes:[[200,200,800,800]],representative:0,state:'pending'});index=draft.length-1;dirty=true;show();$('editor').scrollIntoView({block:'start'});};
 function setBusy(v){busy=v;for(const id of ['editor','batch-list'])$(id).inert=v;list();}
 async function save(){if(!dirty)return true;setBusy(true);try{const j=await request('batch/save/'+sid,{revision,draft});revision=j.revision;dirty=false;status('Zapisano sesję roboczą.');return true;}catch(e){status(e.message,true);return false;}finally{setBusy(false);}}
 async function navigate(i){if(busy||i<0||i>=draft.length)return;sync();if(!await save())return;index=i;show();}
 $('prev').onclick=()=>navigate(index-1);$('next').onclick=()=>navigate(index+1);
 $('save').onclick=()=>{sync();save();};
 $('discard').onclick=async()=>{if(busy||!confirm('Odrzucić niezapisaną partię wraz ze zdjęciem? Przedmioty w magazynie nie zmienią się.'))return;setBusy(true);try{const j=await request('batch/discard/'+sid,{revision});dirty=false;if(j.warning)alert(j.warning);location.href='./batch';}catch(e){status(e.message,true);setBusy(false);}};
 async function decide(state){if(busy)return;sync();const r=current();if(state==='ok'&&((!r.existing&&!r.name.trim())||!r.loc||!Number.isFinite(Number(r.qty))||Number(r.qty)<=0)){status('Podaj nazwę lub istniejący przedmiot, lokalizację i dodatnią ilość.',true);return;}r.state=state;dirty=true;
 if(!await save()){r.state='pending';dirty=true;show();return;}const next=draft.findIndex((v,i)=>i>index&&v.state==='pending');const first=draft.findIndex(v=>v.state==='pending');if(next>=0)index=next;else if(first>=0)index=first;show();}
 $('skip').onclick=()=>decide('skip');$('approve').onclick=()=>decide('ok');
 $('suggest').onclick=async()=>{sync();const r=current(),button=$('suggest');button.disabled=true;$('suggestions').replaceChildren();try{const j=await request('batch/suggestions',r);if(current()!==r)return;
 if(!j.matches.length)$('suggestions').append(el('p','Brak podobnych przedmiotów na stanie. Możesz wybrać istniejący z listy.'));
 for(const m of j.matches){const b=el('button',m.name+' · '+m.score+' pkt · '+m.locations.map(l=>l.path+' ('+l.qty+' '+m.unit+')').join(', '),'outline wide');b.onclick=()=>{$('existing').value=String(m.id);sync();$('new-fields').hidden=true;list();};$('suggestions').append(b);}}catch(e){status(e.message,true);}finally{button.disabled=false;}};
 $('commit').onclick=async()=>{if(busy)return;sync();if(draft.some(r=>r.state==='pending')||!draft.some(r=>r.state==='ok')){status('Najpierw sprawdź wszystkie pozycje.',true);return;}if(!confirm('Zapisać wszystkie zatwierdzone pozycje do magazynu?'))return;if(!await save())return;setBusy(true);try{await request('batch/commit/'+sid,{revision});const locations=[...new Set(draft.filter(r=>r.state==='ok').map(r=>r.loc))];if(locations.length===1&&locations[0]){try{localStorage.setItem(lastKey,String(locations[0]))}catch(e){}}dirty=false;location.reload();}catch(e){status(e.message,true);setBusy(false);}};
 window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
 show();
})();
