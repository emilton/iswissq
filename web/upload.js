'use strict';
(() => {
  function photoError(code,message){const error=new Error(message);error.code=code;return error;}
  function readPhoto(file,{signal,onProgress=()=>{},timeoutMs=90000}={}){
    return new Promise((resolve,reject)=>{
      if(!file||!file.size){reject(photoError('empty_photo','Your phone returned an empty photo. Open it in Photos, let it load, then choose it again.'));return;}
      if(signal?.aborted){reject(new DOMException('Upload canceled.','AbortError'));return;}
      const reader=new FileReader();let settled=false;
      const finish=(error,result)=>{if(settled)return;settled=true;clearTimeout(timer);signal?.removeEventListener('abort',cancel);error?reject(error):resolve(result);};
      const cancel=()=>{finish(new DOMException('Upload canceled.','AbortError'));reader.abort();};
      const timer=setTimeout(()=>{finish(photoError('read_timeout','Your phone has not finished reading the photo. Open it in Photos, let it load, then try again or choose Browse.'));reader.abort();},timeoutMs);
      signal?.addEventListener('abort',cancel,{once:true});
      reader.onprogress=event=>{if(event.lengthComputable)onProgress(event.loaded,event.total);};
      reader.onerror=()=>finish(photoError('unreadable_photo','Your browser could not read that photo. Open it in Photos, let it load, then choose it again or use Browse.'));
      reader.onabort=()=>finish(new DOMException('Upload canceled.','AbortError'));
      reader.onload=()=>{
        if(!(reader.result instanceof ArrayBuffer)||reader.result.byteLength!==file.size){finish(photoError('incomplete_photo','Your phone returned an incomplete photo. Choose it again or use Browse.'));return;}
        // Upload an in-memory byte copy, not a temporary Photos-provider file reference.
        // This preserves the image bytes and avoids holding the native File across network work.
        finish(null,new Blob([reader.result],{type:file.type||'application/octet-stream'}));
      };
      try{reader.readAsArrayBuffer(file);}catch{finish(photoError('unreadable_photo','Your browser could not read that photo. Choose it again or use Browse.'));}
    });
  }
  const exported={readPhoto};
  if(typeof module==='object'&&module.exports)module.exports=exported;
  else window.ISwissQUpload=exported;
})();
