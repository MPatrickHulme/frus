// JFK web image downloader (Dec 13 resume). Queue lines: page_id,folder_id,page_no,n_pages,prio,image_url
window.JFKQ = window.JFKQ || {};
(async () => {
  const Q = window.JFKQ; if (Q.running) return 'already running';
  Q.S = Q.S || {conc: 6, maxSessionBytes: 20e9, bundle: 200};
  if (!Q.lines) { const r = await fetch(Q.url); const t = Q.url.includes('.gz') ? await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).text() : await r.text(); Q.lines = t.trim().split('\n'); }
  Q.pos = +(localStorage.jfkq_pos || 0); Q.batch = +(localStorage.jfkq_batch || 1000);
  Q.bytes = 0; Q.err = 0; Q.times = []; Q.running = true; Q.stop = false; Q.log = [];
  const enc = new TextEncoder();
  async function one(line) {
    const [page_id, folder_id, page_no, n_pages, prio, url] = line.split(',');
    const h = {page_id, folder_id, coll: folder_id.slice(3, 6), page_no: +page_no, n_pages: +n_pages, prio: +prio, image_url: url};
    for (let a = 0; a < 3; a++) {
      try {
        const t0 = performance.now(); const r = await fetch(url); if (!r.ok) throw new Error('http ' + r.status);
        if (/\.pdf(\?|$)/i.test(url)) { const o = new Uint8Array(await r.arrayBuffer()); h.kind = 'pdf'; Q.times.push(performance.now() - t0); return [h, o]; }
        const bm = await createImageBitmap(await r.blob()); const s = Math.min(1, 2200 / Math.max(bm.width, bm.height));
        const c = new OffscreenCanvas(Math.round(bm.width * s), Math.round(bm.height * s)); const x = c.getContext('2d');
        x.filter = 'grayscale(1)'; x.drawImage(bm, 0, 0, c.width, c.height); h.ow = bm.width; h.oh = bm.height; bm.close();
        const o = new Uint8Array(await (await c.convertToBlob({type: 'image/jpeg', quality: 0.7})).arrayBuffer());
        Q.times.push(performance.now() - t0); return [h, o];
      } catch (e) { h.err = String(e); await new Promise(z => setTimeout(z, 3000 * (a + 1))); }
    }
    Q.err++; return [h, new Uint8Array(0)];
  }
  while (!Q.stop && Q.pos < Q.lines.length && Q.bytes < Q.S.maxSessionBytes) {
    const chunk = Q.lines.slice(Q.pos, Q.pos + Q.S.bundle); const res = new Array(chunk.length); let k = 0;
    await Promise.all(Array.from({length: Q.S.conc}, async () => { while (k < chunk.length) { const i = k++; res[i] = await one(chunk[i]); } }));
    let off = 0; const hdr = res.map(([h, o]) => { h.off = off; h.len = o.length; off += o.length; return h; });
    const hb = enc.encode(JSON.stringify(hdr)); const parts = [enc.encode(String(hb.length).padStart(8, '0')), hb, ...res.map(r => r[1])];
    const blob = new Blob(parts); const name = 'jfkweb_b_' + String(Q.batch).padStart(5, '0') + '.bin';
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 60000);
    Q.bytes += blob.size; Q.pos += chunk.length; Q.batch++; localStorage.jfkq_pos = Q.pos; localStorage.jfkq_batch = Q.batch;
    const avg = Q.times.slice(-200).reduce((p, c) => p + c, 0) / Math.max(1, Math.min(200, Q.times.length));
    if (avg > 6000 && Q.S.conc > 3) Q.S.conc -= 1; else if (avg < 2500 && Q.S.conc < 8) Q.S.conc += 1;
    Q.log.push([new Date().toISOString(), name, chunk.length, blob.size, Math.round(avg), Q.S.conc]); if (Q.log.length > 50) Q.log.shift();
    await new Promise(z => setTimeout(z, 1500));
  }
  Q.running = false; return 'stopped at ' + Q.pos;
})();
'started'
