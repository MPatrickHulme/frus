// Bush 41 full-PDF downloader. Inject on a catalog.archives.gov tab, then B41.run(stopBatch).
// Queue: NAID|path (relative to /medialz/presidential-libraries/). Resume: localStorage b41full_pos / b41full_batch.
window.B41=(function(){
const QURL='https://raw.githubusercontent.com/MPatrickHulme/frus/claude/project-thread-q7rc6p/presidential_libraries/bush41_web/b41_fullq.txt';
const enc=new TextEncoder();
function hdr(name,size){const h=new Uint8Array(512);const w=(s,o,l)=>h.set(enc.encode(s).slice(0,l),o);w(name.slice(0,99),0,100);w('0000644\0',100,8);w('0000000\0',108,8);w('0000000\0',116,8);w(size.toString(8).padStart(11,'0')+'\0',124,12);w(Math.floor(Date.now()/1000).toString(8).padStart(11,'0')+'\0',136,12);w('        ',148,8);h[156]=48;w('ustar\0',257,6);w('00',263,2);let s=0;for(const x of h)s+=x;w(s.toString(8).padStart(6,'0')+'\0 ',148,8);return h}
const pad=n=>new Uint8Array((512-n%512)%512);
const S={running:false,stop:false,pos:+localStorage.b41full_pos||0,batch:+localStorage.b41full_batch||0,q:null,bytes:0,saved:[],err:null,cur:0};
async function fetchOne(path,tries=3){for(let t=0;t<tries;t++){try{const r=await fetch('/medialz/presidential-libraries/'+path);if(r.ok)return [200,new Uint8Array(await r.arrayBuffer())];if(r.status==404||r.status==403)return [r.status,null]}catch(e){}await new Promise(r=>setTimeout(r,3000*(t+1)))}return ['ERR',null]}
async function run(stopBatch=1e9,conc=4,maxBytes=350e6,maxFiles=300){
 if(S.running)return 'already running';S.running=true;S.stop=false;
 try{ if(!S.q){S.q=(await (await fetch(QURL)).text()).trim().split('\n').map(l=>l.split('|'));}
 while(S.pos<S.q.length && !S.stop && S.batch<stopBatch){
  const start=S.pos;const parts=[];const log=[];let bytes=0,nf=0,next=S.pos;
  // fill one tar
  async function worker(){while(next<S.q.length && bytes<maxBytes && nf<maxFiles && !S.stop){const i=next++;const [naid,path]=S.q[i];const [st,b]=await fetchOne(path);if(b){parts.push(hdr(naid+'.pdf',b.length),b,pad(b.length));bytes+=b.length;nf++;S.bytes+=b.length;log.push([i,naid,200,b.length])}else log.push([i,naid,st])}}
  await Promise.all(Array.from({length:conc},worker));
  const end=next-1;
  const man=enc.encode(JSON.stringify({start,end,log}));
  const blob=new Blob([...parts,hdr('_log.json',man.length),man,pad(man.length),new Uint8Array(1024)],{type:'application/x-tar'});
  const fname='b41_full_b'+String(S.batch).padStart(4,'0')+'.tar';
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=fname;document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),120000);
  S.saved.push([fname,start,end,nf,bytes]);S.pos=end+1;S.batch++;
  localStorage.b41full_pos=S.pos;localStorage.b41full_batch=S.batch;
  await new Promise(r=>setTimeout(r,5000));
 }}catch(e){S.err=String(e)} S.running=false;return 'stopped'}
function status(){return {running:S.running,pos:S.pos,batch:S.batch,total:S.q&&S.q.length,gb:(S.bytes/1e9).toFixed(2),last:S.saved.slice(-3),err:S.err}}
return {S,run,status,stop:()=>{S.stop=true}};
})();
