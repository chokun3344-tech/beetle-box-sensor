// รัน Apps Script จริง (.gs) ด้วยของจำลอง SpreadsheetApp/ContentService แล้วป้อน POST จากตัวจำลองเฟิร์มแวร์
const fs = require('fs');
const [gsPath, postsPath, secret, outPath] = process.argv.slice(2);
let src = fs.readFileSync(gsPath, 'utf8').replace(/const SECRET = '[^']*';/, `const SECRET = ${JSON.stringify(secret)};`);
const sheets = {};
const mkSheet = n => ({ rows: [], appendRow(r) { this.rows.push(r); }, getLastRow() { return this.rows.length + 1; },
  max: 1000, getMaxRows() { return this.max; }, insertRowsAfter(at, n) { if (at !== this.max) throw Error('insertRowsAfter ' + at); this.max += n; },   // ชีตจริงเริ่มที่ 1,000 แถว
  getRange(r, c, nr, nc) { const sh = this; return { setValues(v) { if (v.length !== nr || v[0].length !== nc) throw Error('size');
    if (r !== sh.rows.length + 2) throw Error('row ' + r); if (r + nr - 1 > sh.max) throw Error('เลยขอบชีต'); v.forEach(x => sh.rows.push(x)); } }; } });
for (const n of ['บันทึก','แผน-ทดลอง','ไข่-หนอน','ด้วง','ตู้','รูป','หมักแมท','เซนเซอร์กล่อง']) sheets[n] = mkSheet(n);
const SpreadsheetApp = { getActive: () => ({ getSheetByName: n => sheets[n] || null }) };
const ContentService = { createTextOutput: s => s };
const _props = {}; const PropertiesService = { getScriptProperties: () => ({ getProperty: k => (k in _props ? _props[k] : null), setProperty: (k, v) => { _props[k] = String(v); } }) };
const LockService = { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) };
const RealDate = Date; let fakeNow = 0;
class FDate extends RealDate { constructor(...a) { if (a.length) super(...a); else super(fakeNow); } static now() { return fakeNow; } }
const doPost = new Function('SpreadsheetApp', 'ContentService', 'Date', 'PropertiesService', 'LockService', src + '\nreturn doPost;')(SpreadsheetApp, ContentService, FDate, PropertiesService, LockService);
const replies = [];
if (fs.existsSync(postsPath)) for (const line of fs.readFileSync(postsPath, 'utf8').split('\n').filter(Boolean)) {
  const p = JSON.parse(line); fakeNow = p.t_ms;
  try { replies.push(doPost({ postData: { contents: JSON.stringify(p.body) } })); } catch (e) { replies.push('EXC ' + e.message); }
}
const rows = sheets['เซนเซอร์กล่อง'].rows.map(r => r.map(x => x instanceof RealDate ? x.getTime() : x));
fs.writeFileSync(outPath, JSON.stringify({ replies, rows }));
