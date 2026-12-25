(()=>{'use strict';
const $=id=>document.getElementById(id);
const form=$('place-form'), file=$('place-photo'), frame=$('place-frame'), image=$('place-image'), rect=$('place-rect'), input=$('place-box'), status=$('place-status'), saved=image.getAttribute('src');
const initial=input.value?JSON.parse(input.value):null;
let box=initial, previous=null, canUndo=false, drawing=null, objectUrl=null;
const keys=['y1','x1','y2','x2'];
const valid=b=>Array.isArray(b)&&b.length===4&&b.every(v=>Number.isFinite(v)&&v>=0&&v<=1000)&&b[2]-b[0]>=5&&b[3]-b[1]>=5;
function message(t,err=false){status.textContent=t;status.className='status '+(err?'error':'ok');}
function render(b=box,temporary=false){
 if(valid(b)){const [y1,x1,y2,x2]=b;rect.setAttribute('x',x1);rect.setAttribute('y',y1);rect.setAttribute('width',x2-x1);rect.setAttribute('height',y2-y1);rect.removeAttribute('hidden');}
 else rect.setAttribute('hidden','');
 if(!temporary){input.value=box?JSON.stringify(box):'';keys.forEach((k,i)=>$('place-'+k).value=box?Math.round(box[i]):'');$('place-clear').disabled=!box;$('place-undo').disabled=!canUndo;}
}
function setBox(b){previous=box;canUndo=true;box=b;render();message(b?'Ramka ustawiona. Zapisz, aby zachować zmiany.':'Ramka usunięta.');}
function point(e){const pos=frame.getBoundingClientRect();return [Math.max(0,Math.min(1000,(e.clientY-pos.top)*1000/pos.height)),Math.max(0,Math.min(1000,(e.clientX-pos.left)*1000/pos.width))];}
function bounds(a,b){return [Math.round(Math.min(a[0],b[0])),Math.round(Math.min(a[1],b[1])),Math.round(Math.max(a[0],b[0])),Math.round(Math.max(a[1],b[1]))];}
frame.onpointerdown=e=>{if(!image.complete||!image.naturalWidth||drawing)return;frame.setPointerCapture(e.pointerId);drawing={id:e.pointerId,start:point(e)};};
frame.onpointermove=e=>{if(drawing?.id===e.pointerId)render(bounds(drawing.start,point(e)),true);};
frame.onpointerup=e=>{if(drawing?.id!==e.pointerId)return;const b=bounds(drawing.start,point(e));drawing=null;if(valid(b))setBox(b);else render();};
frame.onpointercancel=()=>{drawing=null;render();};
image.onload=()=>{frame.hidden=false;render();};
image.onerror=()=>{frame.hidden=true;message('Nie można wyświetlić zdjęcia. Wybierz inny plik.',true);};
file.onchange=()=>{if(objectUrl){URL.revokeObjectURL(objectUrl);objectUrl=null;}
 drawing=null;previous=null;canUndo=false;
 if(file.files[0]){objectUrl=URL.createObjectURL(file.files[0]);box=null;image.src=objectUrl;frame.hidden=false;message('Narysuj ramkę na nowym zdjęciu.');}
 else if(saved){box=initial;image.src=saved;frame.hidden=false;message('Przywrócono zapisane zdjęcie.');}
 else{box=null;image.removeAttribute('src');frame.hidden=true;}
 render();};
$('place-clear').onclick=()=>setBox(null);
$('place-undo').onclick=()=>{const old=box;box=previous;previous=old;canUndo=false;render();message('Cofnięto zmianę ramki.');};
$('place-set').onclick=()=>{const vals=keys.map(k=>$('place-'+k).value);if(vals.some(v=>!v.trim())){message('Wpisz wszystkie współrzędne.',true);return;}const b=vals.map(Number);if(!valid(b)||frame.hidden){message('Wybierz zdjęcie i popraw współrzędne ramki.',true);return;}setBox(b);};
form.onsubmit=e=>{if(!saved&&!file.files[0]){e.preventDefault();message('Wybierz zdjęcie miejsca.',true);return;}if(file.files[0]&&(!image.complete||!image.naturalWidth)){e.preventDefault();message('Poczekaj na podgląd zdjęcia lub wybierz poprawny plik.',true);return;}$('place-save').disabled=true;};
render();
})();
