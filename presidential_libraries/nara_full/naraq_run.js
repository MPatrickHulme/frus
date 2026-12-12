// NARAQ: NARA no-text / cut-off object downloader (Truman first). Thread "Download all relevant Truman and NARA library files", Dec 12 2026.
// Queue naraq_v1.txt lines lib|naid|path|tier|kind. Fetch /medialz/<path>. Uncompressed TIFF pages are decoded and re-encoded
// as grayscale JPEG at <=2550 px wide (~300 dpi) to save ~99% space; other files saved as-is.
// Tars <lib>_nara_bNNNN.tar in Downloads; members naid__file + _log.json. Resume: localStorage naraq_pos, naraq_batch_<lib>.
window.NARAQ=(function(){
const QURL='https://raw.githubusercontent.com/MPatrickHulme/frus/claude/project-thread-raqoy6/presidential_libraries/nara_full/naraq_v1.txt';
const enc=new TextEncoder();
function hdr(name,size){const h=new Uint8Array(512);const w=(s,o,l)=>h.set(enc.encode(s).slice(0,l),o);w(name.slice(0,99),0,100);w('0000644\0',100,8);w('0000000\0',108,8);w('0000000\0',116,8);w(size.toString(8).padStart(11,'0')+'\0',124,12);w(Math.floor(Date.now()/1000).toString(8).padStart(11,'0')+'\0',136,12);w('        ',148,8);h[156]=48;w('ustar\0',257,6);w('00',263,2);let s=0;for(const x of h)s+=x;w(s.toString(8).padStart(6,'0')+'\0 ',148,8);return h}
const pad=n=>new Uint8Array((512-n%512)%512);
const S={running:false,stop:false,pos:+localStorage.naraq_pos||0,q:null,bytes:0,raw:0,maxSessionBytes:6e9,saved:[],err:null,conv:0,keep:0,started:Date.now(),maxW:2550,quality:0.8};
async function fetchOne(path,tries=3){for(let t=0;t<tries;t++){try{const r=await fetch('/medialz/'+path);if(r.ok){const ct=r.headers.get('content-type')||'';if(ct.includes('text/html'))return ['HTML',null];return [200,new Uint8Array(await r.arrayBuffer())]}if(r.status==404||r.status==403)return [r.status,null]}catch(e){}await new Promise(r=>setTimeout(r,3000*(t+1)))}return ['ERR',null]}
async function tiffToJpeg(u8){
 const dv=new DataView(u8.buffer,u8.byteOffset,u8.byteLength);const bo=dv.getUint16(0);if(bo!=0x4949&&bo!=0x4d4d)return null;const le=bo==0x4949;
 const g16=o=>dv.getUint16(o,le),g32=o=>dv.getUint32(o,le);const ifd=g32(4);const n=g16(ifd);const T={};
 const val=(typ,cnt,off)=>{const sz=typ==3?2:4;const at=cnt*sz<=4?off:g32(off);const a=[];for(let i=0;i<cnt;i++)a.push(typ==3?g16(at+i*2):g32(at+i*4));return a};
 for(let i=0;i<n;i++){const e=ifd+2+i*12;const tag=g16(e),typ=g16(e+2),cnt=g32(e+4);if(typ==3||typ==4)T[tag]=val(typ,cnt,e+8)}
 const W=T[256][0],H=T[257][0],comp=(T[259]||[1])[0],spp=(T[277]||[1])[0],bps=(T[258]||[8])[0],pi=(T[262]||[1])[0],pc=(T[284]||[1])[0];
 if(comp!=1||bps!=8||pc!=1||!(spp==1||spp==3||spp==4))return null;
 const offs=T[273],cnts=T[279];const img=new ImageData(W,H);const d=img.data;let p=0;
 for(let s=0;s<offs.length;s++){const o=offs[s],c=cnts[s];for(let k=o;k<o+c;k+=spp){let v;if(spp==1){v=u8[k];if(pi==0)v=255-v}else v=(u8[k]*77+u8[k+1]*150+u8[k+2]*29)>>8;d[p]=d[p+1]=d[p+2]=v;d[p+3]=255;p+=4;if(p>=d.length)break}if(p>=d.length)break}
 const c1=new OffscreenCanvas(W,H);c1.getContext('2d').putImageData(img,0,0);
 const sc=Math.min(1,S.maxW/W);const w2=Math.round(W*sc),h2=Math.round(H*sc);const c2=new OffscreenCanvas(w2,h2);const x=c2.getContext('2d');x.imageSmoothingQuality='high';x.drawImage(c1,0,0,w2,h2);
 const b=await c2.convertToBlob({type:'image/jpeg',quality:S.quality});return new Uint8Array(await b.arrayBuffer())}
async function run(conc=6,maxBytes=400e6,maxFiles=1500){
 if(S.running)return 'already running';S.running=true;S.stop=false;
 try{ if(!navigator._naraqLock){navigator._naraqLock=1;navigator.locks.request('naraq_keepalive',()=>new Promise(()=>{}))}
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
  const bk='naraq_batch_'+lib;const bn=+localStorage[bk]||0;
  const fname=lib.toLowerCase()+'_nara_b'+String(bn).padStart(4,'0')+'.tar';
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=fname;document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),120000);
  S.saved.push([fname,start,end,nf,bytes,new Date().toISOString()]);S.pos=end+1;
  localStorage.naraq_pos=S.pos;localStorage[bk]=bn+1;
  await new Promise(r=>setTimeout(r,3000));
 }}catch(e){S.err=String(e)} S.running=false;return 'stopped'}
function status(){const h=(Date.now()-S.started)/3600e3;return {running:S.running,pos:S.pos,total:S.q&&S.q.length,gb:(S.bytes/1e9).toFixed(2),rawgb:(S.raw/1e9).toFixed(1),cap:S.maxSessionBytes/1e9,conv:S.conv,keep:S.keep,rawMBps:(S.raw/1e6/(h*3600)).toFixed(1),last:S.saved.slice(-3),err:S.err}}
return {S,run,status,stop:()=>{S.stop=true},tiffToJpeg};
})();
'NARAQ loaded'
