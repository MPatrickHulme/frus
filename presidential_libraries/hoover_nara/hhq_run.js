// NARAQ: NARA no-text / cut-off object downloader (Truman first). Thread "Download all relevant Truman and NARA library files", Dec 12 2026.
// Queue naraq_v1.txt lines lib|naid|path|tier|kind. Fetch /medialz/<path>. Uncompressed TIFF pages are decoded and re-encoded
// as grayscale JPEG at <=2550 px wide (~300 dpi) to save ~99% space; other files saved as-is.
// Tars <lib>_nara_bNNNN.tar in Downloads; members naid__file + _log.json. Resume: localStorage hhq_pos, hhq_batch_<lib>.
window.HHQ=(function(){
const QURL='https://raw.githubusercontent.com/MPatrickHulme/frus/'+(window.HHQ_SHA||'claude/project-thread-cteefw')+'/presidential_libraries/hoover_nara/hh_q.txt';
const enc=new TextEncoder();
function hdr(name,size){const h=new Uint8Array(512);const w=(s,o,l)=>h.set(enc.encode(s).slice(0,l),o);w(name.slice(0,99),0,100);w('0000644\0',100,8);w('0000000\0',108,8);w('0000000\0',116,8);w(size.toString(8).padStart(11,'0')+'\0',124,12);w(Math.floor(Date.now()/1000).toString(8).padStart(11,'0')+'\0',136,12);w('        ',148,8);h[156]=48;w('ustar\0',257,6);w('00',263,2);let s=0;for(const x of h)s+=x;w(s.toString(8).padStart(6,'0')+'\0 ',148,8);return h}
const pad=n=>new Uint8Array((512-n%512)%512);
const S={running:false,stop:false,pos:+localStorage.hhq_pos||0,q:null,bytes:0,raw:0,maxSessionBytes:6e9,saved:[],err:null,conv:0,keep:0,started:Date.now(),maxW:2550,quality:0.8,workers:4};
async function fetchOne(path,tries=3){for(let t=0;t<tries;t++){try{const r=await fetch('/medialz/'+path);if(r.ok){const ct=r.headers.get('content-type')||'';if(ct.includes('text/html'))return ['HTML',null];return [200,new Uint8Array(await r.arrayBuffer())]}if(r.status==404||r.status==403)return [r.status,null]}catch(e){}await new Promise(r=>setTimeout(r,3000*(t+1)))}return ['ERR',null]}
async function tiffToJpegMain(u8,maxW,q){
 const dv=new DataView(u8.buffer,u8.byteOffset,u8.byteLength);const bo=dv.getUint16(0);if(bo!=0x4949&&bo!=0x4d4d)return null;const le=bo==0x4949;
 const g16=o=>dv.getUint16(o,le),g32=o=>dv.getUint32(o,le);const ifd=g32(4);const n=g16(ifd);const T={};
 const val=(typ,cnt,off)=>{const sz=typ==3?2:4;const at=cnt*sz<=4?off:g32(off);const a=[];for(let i=0;i<cnt;i++)a.push(typ==3?g16(at+i*2):g32(at+i*4));return a};
 for(let i=0;i<n;i++){const e=ifd+2+i*12;const tag=g16(e),typ=g16(e+2),cnt=g32(e+4);if(typ==3||typ==4)T[tag]=val(typ,cnt,e+8)}
 const W=T[256][0],H=T[257][0],comp=(T[259]||[1])[0],spp=(T[277]||[1])[0],bps=(T[258]||[8])[0],pi=(T[262]||[1])[0],pc=(T[284]||[1])[0],rps=(T[278]||[H])[0];
 if(comp!=1||bps!=8||pc!=1||!(spp==1||spp==3||spp==4))return null;
 const offs=T[273];const sc=Math.min(1,maxW/W);const w2=Math.round(W*sc),h2=Math.round(H*sc);
 const img=new ImageData(w2,h2);const d=img.data;const rs=W*spp;
 const ro=r=>offs[(r/rps)|0]+(r%rps)*rs;
 const xs=new Int32Array(w2);for(let x=0;x<w2;x++)xs[x]=Math.min(W-2,(x/sc)|0)*spp;
 const lum=(k)=>spp==1?(pi==0?255-u8[k]:u8[k]):(u8[k]*77+u8[k+1]*150+u8[k+2]*29)>>8;
 let p=0;for(let y=0;y<h2;y++){const sy=Math.min(H-2,(y/sc)|0);const a=ro(sy),b=ro(sy+1);for(let x=0;x<w2;x++){const k=xs[x];const v=(lum(a+k)+lum(a+k+spp)+lum(b+k)+lum(b+k+spp))>>2;d[p]=d[p+1]=d[p+2]=v;d[p+3]=255;p+=4}}
 const c2=new OffscreenCanvas(w2,h2);c2.getContext('2d').putImageData(img,0,0);
 const bl=await c2.convertToBlob({type:'image/jpeg',quality:q});return new Uint8Array(await bl.arrayBuffer())}
// worker pool (blob workers are allowed on catalog.archives.gov)
const POOL=[];let pid=0;const pend={};
function pool(n=4){if(POOL.length)return;const src='self.onmessage=async e=>{const {id,buf,maxW,q}=e.data;try{const f='+tiffToJpegMain.toString()+';const j=await f(new Uint8Array(buf),maxW,q);self.postMessage({id,j},j?[j.buffer]:[])}catch(err){self.postMessage({id,err:String(err)})}}';const url=URL.createObjectURL(new Blob([src],{type:'text/javascript'}));for(let i=0;i<n;i++){const w=new Worker(url);w.busy=0;w.onmessage=e=>{w.busy--;const p=pend[e.data.id];delete pend[e.data.id];p(e.data)};POOL.push(w)}}
function tiffToJpeg(u8){pool(S.workers);const w=POOL.reduce((a,b)=>a.busy<=b.busy?a:b);w.busy++;const id=++pid;const copy=u8.slice().buffer;return new Promise(res=>{pend[id]=d=>res(d.err?Promise.reject(d.err):d.j);w.postMessage({id,buf:copy,maxW:S.maxW,q:S.quality},[copy])})}
async function run(conc=6,maxBytes=400e6,maxFiles=1500){
 if(S.running)return 'already running';S.running=true;S.stop=false;
 try{ if(!navigator._hhqLock){navigator._hhqLock=1;navigator.locks.request('hhq_keepalive',()=>new Promise(()=>{}))}
 if(!S.q){S.q=(await (await fetch(QURL+'?t='+Date.now())).text()).trim().split('\n').map(l=>l.split('|'));}
 while(S.pos<S.q.length && !S.stop && S.bytes<S.maxSessionBytes){
  const start=S.pos;const lib=S.q[start][0];const parts=[];const log=[];let bytes=0,nf=0,next=S.pos;
  async function worker(){while(next<S.q.length && S.q[next][0]===lib && bytes<maxBytes && nf<maxFiles && !S.stop){const i=next++;const [,naid,path,tier,kind]=S.q[i];const [st,b0]=await fetchOne(path);
   if(b0){let b=b0,fn=naid+'__'+path.split('/').pop(),how='raw';S.raw+=b0.length;
    if(/\.tiff?$/i.test(fn)){try{const j=await tiffToJpeg(b0);if(j){b=j;fn=fn.replace(/\.tiff?$/i,'.jpg');how='jpg';S.conv++}else S.keep++}catch(e){S.keep++;how='raw_err'}}
    parts.push(hdr(fn,b.length),b,pad(b.length));bytes+=b.length;nf++;S.bytes+=b.length;log.push([i,naid,200,b0.length,b.length,how,fn])}
   else log.push([i,naid,st])}}
  await Promise.all(Array.from({length:conc},worker));
  const end=next-1;
  const man=enc.encode(JSON.stringify({lib,start,end,log}));
  const blob=new Blob([...parts,hdr('_log.json',man.length),man,pad(man.length),new Uint8Array(1024)],{type:'application/x-tar'});
  const bk='hhq_batch_'+lib;const bn=+localStorage[bk]||0;
  const fname=lib.toLowerCase()+'_nara_b'+String(bn).padStart(4,'0')+'.tar';
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=fname;document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),120000);
  S.saved.push([fname,start,end,nf,bytes,new Date().toISOString()]);S.pos=end+1;
  localStorage.hhq_pos=S.pos;localStorage[bk]=bn+1;
  await new Promise(r=>setTimeout(r,3000));
 }}catch(e){S.err=String(e)} S.running=false;return 'stopped'}
function status(){const h=(Date.now()-S.started)/3600e3;return {running:S.running,pos:S.pos,total:S.q&&S.q.length,gb:(S.bytes/1e9).toFixed(2),rawgb:(S.raw/1e9).toFixed(1),cap:S.maxSessionBytes/1e9,conv:S.conv,keep:S.keep,rawMBps:(S.raw/1e6/(h*3600)).toFixed(1),last:S.saved.slice(-3),err:S.err}}
return {S,run,status,stop:()=>{S.stop=true},tiffToJpeg};
})();
'NARAQ loaded'
