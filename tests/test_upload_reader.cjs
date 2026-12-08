const {test}=require('node:test');
const assert=require('node:assert/strict');
const {readPhoto}=require('../web/upload.js');

class Reader {
  readAsArrayBuffer(file){
    this.file=file;
    if(file.hang)return;
    queueMicrotask(()=>{
      if(this.aborted)return;
      if(file.fail){this.onerror();return;}
      this.result=file.bytes;
      this.onprogress?.({lengthComputable:true,loaded:file.size,total:file.size});
      this.onload();
    });
  }
  abort(){this.aborted=true;this.onabort?.();}
}
global.FileReader=Reader;
const fixture=()=>{const bytes=new Uint8Array([0,0,0,24,102,116,121,112,104,101,105,99,0,255,33]).buffer;return {bytes,size:bytes.byteLength,type:'image/heic',name:'IMG_1234.HEIC'};};

test('snapshots all photo bytes into an independent upload Blob without conversion',async()=>{
  const file=fixture(),progress=[];
  const blob=await readPhoto(file,{onProgress:(...args)=>progress.push(args)});
  assert.equal(blob.type,'image/heic');
  assert.deepEqual(new Uint8Array(await blob.arrayBuffer()),new Uint8Array(file.bytes));
  assert.deepEqual(progress,[[file.size,file.size]]);
  new Uint8Array(file.bytes).fill(0); // The Photos-provider reference can now disappear/change.
  assert.equal(new Uint8Array(await blob.arrayBuffer())[8],104);
});
test('rejects an unreadable native photo with a visible recovery message',async()=>{
  await assert.rejects(readPhoto({...fixture(),fail:true}),error=>error.code==='unreadable_photo'&&error.message.includes('Photos'));
});
test('rejects an empty or partially materialized photo before a request is made',async()=>{
  await assert.rejects(readPhoto({...fixture(),size:0}),error=>error.code==='empty_photo');
  await assert.rejects(readPhoto({...fixture(),size:100}),error=>error.code==='incomplete_photo');
});
test('times out a stuck provider read and permits retry',async()=>{
  await assert.rejects(readPhoto({...fixture(),hang:true},{timeoutMs:5}),error=>error.code==='read_timeout');
  assert.equal((await readPhoto(fixture())).size,fixture().size);
});
test('cancellation aborts an active provider read',async()=>{
  const controller=new AbortController();
  const pending=readPhoto({...fixture(),hang:true},{signal:controller.signal});
  controller.abort();
  await assert.rejects(pending,{name:'AbortError'});
});
test('an already-canceled selection does not start reading',async()=>{
  const controller=new AbortController();controller.abort();
  await assert.rejects(readPhoto(fixture(),{signal:controller.signal}),{name:'AbortError'});
});
