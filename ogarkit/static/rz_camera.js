(()=>{'use strict';
function camera(video,status,startButton,stopButton,onReady,onStop){
 let stream=null,generation=0,pending=false;
 function stop(message=''){
  generation++;pending=false;if(stream)stream.getTracks().forEach(t=>t.stop());stream=null;
  video.srcObject=null;video.hidden=true;startButton.hidden=false;startButton.disabled=false;stopButton.hidden=true;
  status.textContent=message;onStop?.();
 }
 async function start(){
  if(stream||pending)return;const token=++generation;pending=true;
  startButton.disabled=true;stopButton.hidden=false;status.textContent='Uruchamianie aparatu…';
  try{
   if(!navigator.mediaDevices?.getUserMedia)throw Error('Brak dostępu do aparatu');
   const next=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
   if(token!==generation){next.getTracks().forEach(t=>t.stop());return}
   stream=next;video.srcObject=stream;video.hidden=false;await video.play();
   if(token!==generation)return;
   pending=false;startButton.hidden=true;startButton.disabled=false;status.textContent='';onReady?.(token);
  }catch(e){if(token===generation)stop('Nie udało się uruchomić aparatu. Spróbuj ponownie lub skorzystaj z opcji poniżej.')}
 }
 startButton.addEventListener('click',start);stopButton.addEventListener('click',()=>stop('Aparat wyłączony.'));
 window.addEventListener('pagehide',()=>stop());
 document.addEventListener('visibilitychange',()=>{if(document.hidden)stop('Aparat wyłączony.')});
 return {start,stop,active:token=>!!stream&&generation===token,token:()=>generation};
}
const qr=document.getElementById('rz-qr-camera');
if(qr){
 const video=document.getElementById('camera'),status=document.getElementById('scanstatus'),start=document.getElementById('rz-qr-start'),stop=document.getElementById('rz-qr-stop');
 let detector;
 const c=camera(video,status,start,stop,token=>{
  status.textContent='Skieruj aparat na etykietę QR.';
  async function scan(){
   if(!c.active(token))return;
   try{
    if(video.readyState>=2){
     const codes=await detector.detect(video);if(!c.active(token))return;
     const code=codes.find(x=>x.rawValue)?.rawValue;
     if(code){c.stop();location.href='./?tab=scan&code='+encodeURIComponent(code);return}
    }
   }catch(e){if(c.active(token))status.textContent='Nie można odczytać obrazu. Spróbuj ponownie lub wpisz kod ręcznie.'}
   if(c.active(token))setTimeout(scan,200);
  }scan();
 });
 try{if(!window.BarcodeDetector)throw Error();detector=new BarcodeDetector({formats:['qr_code']});}
 catch(e){start.disabled=true;status.textContent='Ta przeglądarka nie obsługuje skanowania QR. Wpisz kod ręcznie.'}
 if(detector&&qr.dataset.rzQrAuto==='1')c.start();
}
for(const form of document.querySelectorAll('[data-rz-add]')){
 const panel=form.querySelector('[data-rz-photo-camera]'),input=form.elements.photo,preview=form.querySelector('[data-rz-capture-preview]');
 let url,stage='';
 function previewFile(){if(url)URL.revokeObjectURL(url);url=null;const file=input.files[0];preview.hidden=!file;if(file){url=URL.createObjectURL(file);preview.src=url}else preview.removeAttribute('src')}
 if(!panel){input.addEventListener('change',previewFile);continue}
 const video=panel.querySelector('[data-rz-camera-video]'),status=panel.querySelector('[data-rz-camera-status]'),start=panel.querySelector('[data-rz-camera-start]'),capture=panel.querySelector('[data-rz-camera-capture]'),stop=panel.querySelector('[data-rz-camera-stop]'),native=panel.querySelector('[data-rz-native-camera]'),nativeWrap=panel.querySelector('[data-rz-native-wrap]'),recognize=form.querySelector('[data-rz-recognize]');
 const c=camera(video,status,start,stop,()=>{capture.hidden=false;capture.disabled=false;nativeWrap.hidden=true},()=>{capture.hidden=true;capture.disabled=false;nativeWrap.hidden=false});
 function useFile(file){
  if(!file||stage!=='photo')return;
  try{const dt=new DataTransfer();dt.items.add(file);input.files=dt.files;if(!input.files.length)throw Error();}
  catch(e){c.stop('Nie można przekazać zdjęcia. Wybierz plik w polu Zdjęcie i rozpoznaj AI.');return}
  input.dispatchEvent(new Event('change',{bubbles:true}));window.recognize(recognize);
 }
 form.addEventListener('og-stage',e=>{stage=e.detail.stage;panel.hidden=stage!=='photo';nativeWrap.hidden=false;if(stage==='photo')c.start();else c.stop()});
 input.addEventListener('change',()=>{previewFile();c.stop()});
 capture.addEventListener('click',()=>{
  if(recognize.disabled||!video.videoWidth||!video.videoHeight)return;
  capture.disabled=true;const token=c.token(),factor=Math.min(1,2560/Math.max(video.videoWidth,video.videoHeight));
  const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(video.videoWidth*factor));canvas.height=Math.max(1,Math.round(video.videoHeight*factor));
  try{canvas.getContext('2d').drawImage(video,0,0,canvas.width,canvas.height);canvas.toBlob(blob=>{capture.disabled=false;if(!c.active(token)||stage!=='photo')return;if(blob)useFile(new File([blob],'zdjecie.jpg',{type:'image/jpeg'}));else status.textContent='Nie udało się zrobić zdjęcia.'},'image/jpeg',.9)}catch(e){capture.disabled=false;status.textContent='Nie udało się zrobić zdjęcia.'}
 });
 native.addEventListener('change',()=>{if(native.files[0]&&!recognize.disabled)useFile(native.files[0]);native.value=''});
 window.addEventListener('pagehide',()=>{if(url)URL.revokeObjectURL(url)});
}
})();
