(()=>{'use strict';
const form=document.getElementById('location-content-form'),file=document.getElementById('content-photo'),preview=document.getElementById('content-preview'),remove=document.getElementById('remove-photo'),ai=document.getElementById('describe-ai'),status=document.getElementById('describe-status');
const saved=preview.getAttribute('src');let objectUrl=null;
function refreshPhoto(){if(objectUrl){URL.revokeObjectURL(objectUrl);objectUrl=null;}if(file.files[0]){objectUrl=URL.createObjectURL(file.files[0]);preview.src=objectUrl;preview.hidden=false;if(remove)remove.checked=false;}else if(saved&&!remove?.checked){preview.src=saved;preview.hidden=false;}else{preview.removeAttribute('src');preview.hidden=true;}}
file.addEventListener('change',refreshPhoto);remove?.addEventListener('change',()=>{if(remove.checked)file.value='';refreshPhoto();});
if(ai)ai.onclick=async()=>{const chosen=file.files[0];if(!chosen&&(!saved||remove?.checked)){status.textContent='Najpierw wybierz zdjęcie.';return;}const desc=document.getElementById('description'),tags=document.getElementById('content-tags'),oldDesc=desc.value,oldTags=tags.value;if((oldDesc.trim()||oldTags.trim())&&!confirm('Zastąpić bieżący opis i tagi sugestią AI?'))return;
ai.disabled=true;status.textContent='Analiza zdjęcia…';status.className='status';
try{const fd=new FormData();if(chosen)fd.append('photo',chosen);const r=await fetch(location.pathname.replace(/\/$/,'')+'/ai',{method:'POST',body:fd});let j;try{j=await r.json();}catch(e){throw Error('Nieprawidłowa odpowiedź (HTTP '+r.status+')');}if(!r.ok)throw Error(j.error||'Błąd AI');if(file.files[0]!==chosen||remove?.checked||desc.value!==oldDesc||tags.value!==oldTags)throw Error('Zdjęcie lub opis zmieniono podczas analizy. Ponów rozpoznawanie.');desc.value=j.description;tags.value=j.tags;status.className='status ok';status.textContent='Sprawdź opis i tagi przed zapisaniem.';}
catch(e){status.className='status error';status.textContent=e.message;}finally{ai.disabled=false;}};
form.addEventListener('submit',()=>{form.querySelector('button[type=submit]').disabled=true;});
})();
