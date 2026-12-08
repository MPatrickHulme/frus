// Step 2 of Michael's "do all" (Dec 8 2026): war-year hearing searches in ProQuest Congressional + in-browser PDF text.
// SEARCH (advanced search page, FDV = t:formdata of #advSearchForm): hsearch(q, y, y) for every war-year in Q below,
//   hearings only, field all-fields-except-full-text; rsIds in localStorage WARRS. Pagination on a congresult page
//   (hpageX, 100/page) -> window.WRES. New = ids not in IndexedDB hearings/hear, unpub/text, HPARTS, PILOT_META.
//   Q = {wwi:['German*',1914,1918], wwii:['German* OR Japan*',1935,1945], korea:['Korea*',1950,1953],
//        vietnam:['Vietnam* OR "Viet Nam" OR Indochina OR Indo-China OR Cambodia* OR Laos OR Laotian',1954,1975],
//        gulf:['Iraq* OR Kuwait* OR Saddam OR "Persian Gulf"',1990,1991], afghanistan:['Afghan* OR Taliban',2001,2021],
//        iraq:['Iraq*',2002,2011]}  (terms = war_topics.CTX, so the hearing context rule sees the same words)
// Result Dec 8 15:05 UTC: 3,018 hits, 1,970 new hearings (1,833 with PDFs, ~25 GB). Metadata IndexedDB warh/meta,
//   8 size-balanced parts warh/parts. Worker tabs: window.PARTK=k, then WWORKER; text -> warh/hear (resumable).
/* WWORKER */
(async()=>{const K=window.PARTK;window.gd=(data,url)=>new Promise((res,rej)=>Base.Methods.getData(data,url,r=>res(r),e=>rej(e)));
const odb=()=>new Promise((res,rej)=>{const r=indexedDB.open('warh',1);r.onsuccess=()=>res(r.result);r.onerror=()=>rej(r.error)});
const db=await odb();const get=(st,k)=>new Promise((res,rej)=>{const q=db.transaction(st).objectStore(st).get(k);q.onsuccess=()=>res(q.result);q.onerror=rej});
const keys=st=>new Promise((res,rej)=>{const q=db.transaction(st).objectStore(st).getAllKeys();q.onsuccess=()=>res(q.result);q.onerror=rej});
const put=o=>new Promise((res,rej)=>{const tx=db.transaction('hear','readwrite');tx.objectStore('hear').put(o);tx.oncomplete=res;tx.onerror=()=>rej(tx.error)});
const part=await get('parts',K);const done=new Set(await keys('hear'));const recs=part.recs.filter(r=>!done.has(r.id));
const pdfjs=await import('/assets/ctx/b8b6e0ae/js/pdfjs-4.5.136/build/pdf.mjs');pdfjs.GlobalWorkerOptions.workerSrc='/assets/ctx/b8b6e0ae/js/pdfjs-4.5.136/build/pdf.worker.mjs';
const getPdfs=async(rec)=>{const r=await gd({uri:'/app-gis/hearing/'+rec.id,gisType:'Hearing',gisDocType:'Hearing',pubDate:rec.p},ResultObj.getPdfsUrl);const co=r.data?JSON.parse(r.data):null;return co?(co.pdfLinkList||[]).map(h=>{const m=h.match(/href=['"]([^'"]+)/);const u=m?m[1].replace(/&amp;/g,'&'):'';return u.slice(u.indexOf('pvid=')+5)}).filter(Boolean):[]};
const pdfText=async(url)=>{const buf=await (await fetch(url,{credentials:'include'})).arrayBuffer();const nb=buf.byteLength;const doc=await pdfjs.getDocument({data:buf,disableFontFace:true,isEvalSupported:false}).promise;const pages=[];for(let p=1;p<=doc.numPages;p++){const pg=await doc.getPage(p);const tc=await pg.getTextContent();let s='',lastY=null;for(const it of tc.items){const y=it.transform?it.transform[5]:null;if(lastY!==null&&y!==null&&Math.abs(y-lastY)>2)s+='\n';s+=it.str;if(it.hasEOL)s+='\n';lastY=y}pages.push(s);pg.cleanup()}const n=doc.numPages;await doc.destroy();return {bytes:nb,pages:n,text:pages.join('\n\f\n')}};
window.WST={k:K,total:part.recs.length,skipped:part.recs.length-recs.length,done:0,err:0,started:new Date().toISOString()};const q=[...recs];
const work=async()=>{while(q.length){const rec=q.shift();const o={id:rec.id,published:rec.p,files:[]};try{const urls=await getPdfs(rec);for(const u of urls){let tries=0;while(true){try{const x=await pdfText(u);o.files.push({pdf:(u.match(/pdf=([^&]+)/)||[])[1],bytes:x.bytes,pages:x.pages,chars:x.text.length,text:x.text});break}catch(e){if(++tries>=3){o.files.push({pdf:(u.match(/pdf=([^&]+)/)||[])[1],err:String(e)});WST.err++;break}await new Promise(r=>setTimeout(r,3000))}}}if(!urls.length)o.err='no pdf links'}catch(e){o.err=String(e);WST.err++}o.fetched=new Date().toISOString();await put(o);WST.done++}};
await Promise.all([work(),work()]);WST.fin=new Date().toISOString()})();
