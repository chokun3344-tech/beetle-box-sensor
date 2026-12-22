// Apps Script ตัวเดียวของชีต "ทะเบียนด้วง" — รับงานจาก Claude Code (type:'row'), เครื่องวัดแมทหมัก (ไม่มี type)
// และเครื่องวัดกล่องด้วง (type:'box')
// ติดตั้ง: ชีต > ส่วนขยาย > Apps Script > วางไฟล์นี้ > ตั้ง SECRET > Deploy > New deployment > Web app
//          Execute as: Me · Who has access: Anyone > คัดลอก URL
//          ใส่ใน Beetle-Registry\.env :  SHEET_URL=<url>  และ  SHEET_SECRET=<คำลับเดียวกัน>
//          ใส่ใน mat_meter.ino และ box_sensor\secrets.h : SCRIPT_URL / SECRET ค่าเดียวกัน
//          แก้ไฟล์นี้ภายหลัง: Deploy > Manage deployments > แก้ (ดินสอ) > Version: New version (URL เดิม)
const SECRET = '';   // ต้องตั้งก่อน Deploy (ว่าง = ปิดการเขียนทั้งหมด)
const TABS = ['บันทึก', 'แผน-ทดลอง', 'ไข่-หนอน', 'ด้วง', 'ตู้', 'รูป', 'หมักแมท', 'เซนเซอร์กล่อง'];

// ห่อ error ทั้งหมด: ตอบ "error: ..." (ไม่ใช่ ok) → เครื่องวัดจะไม่ล้างบัฟเฟอร์ข้อมูล
function doPost(e) {
  try { return doPostInner(e); }
  catch (err) { return out('error: ' + err.message); }
}
// กันสูตรถูกฝังจากค่าที่ส่งเข้า: ขึ้นต้น = + - @ → Sheets ประมวลเป็นสูตร (เช่น IMPORTRANGE/HYPERLINK)
function safe(v) {
  return (typeof v === 'string' && /^[=+\-@]/.test(v)) ? "'" + v : v;
}
function doPostInner(e) {
  if (!SECRET) return out('error: ยังไม่ได้ตั้ง SECRET ในสคริปต์ (ปิดการเขียนไว้)');   // ว่าง = เปิดโล่ง → ปิดไว้
  const d = JSON.parse(e.postData.contents);
  if (d.secret !== SECRET) return out('denied');
  const ss = SpreadsheetApp.getActive();
  if (d.type === 'row') {                       // จาก tools/sheet_push.py
    if (TABS.indexOf(d.tab) < 0 || !Array.isArray(d.values)) return out('bad');
    if (d.reqId) {                              // กันซ้ำเมื่อคำตอบหาย: reqId เคยเขียนแล้ว = ข้าม
      const rp = PropertiesService.getScriptProperties();
      if (rp.getProperty('req_' + d.reqId)) return out('dup');
      rp.setProperty('req_' + d.reqId, '1');
    }
    ss.getSheetByName(d.tab).appendRow(d.values.map(safe));
    return out('ok');
  }
  if (d.type === 'box') {                       // เครื่องวัดกล่องด้วง: หลายแถวต่อครั้ง, age = วินาทีก่อนส่ง
    const lock = LockService.getScriptLock(); lock.waitLock(20000);
    try {
      const sh = ss.getSheetByName('เซนเซอร์กล่อง');
      const now = Date.now();
      const v = x => (x === null || x === undefined) ? '' : safe(x);
      // ตัดแถวซ้ำ: เครื่องส่งซ้ำได้ถ้าคำตอบ HTTP หาย → จำ (boot, seq) ล่าสุดต่อกล่อง
      const props = PropertiesService.getScriptProperties();
      const key = 'box_last_' + d.id;
      const last = JSON.parse(props.getProperty(key) || '{"boot":-1,"seq":-1}');
      const fresh = (d.rows || []).filter(r => d.boot !== last.boot || r.seq > last.seq);
      const rows = fresh.map(r => [new Date(now - r.age * 1000), d.id, v(r.tA), v(r.rh), v(r.tM), v(r.tM2),
        v(r.mo), v(r.mv), v(r.co2), v(r.lux), v(r.bat), r.al || '', d.rssi, d.fw]);
      if (rows.length) sh.getRange(sh.getLastRow() + 1, 1, rows.length, rows[0].length).setValues(rows);
      if (fresh.length) props.setProperty(key, JSON.stringify({ boot: d.boot, seq: Math.max(...fresh.map(r => r.seq)) }));
      return out('ok ' + rows.length + '/' + (d.rows || []).length);
    } finally { lock.releaseLock(); }
  }
  // ไม่มี type = เครื่องวัดแมทหมัก
  ss.getSheetByName('หมักแมท').appendRow([new Date(), d.bin, d.tCore, d.tAir, d.dT, d.moist,
    d.nh3, d.nh3Ratio, d.phase, d.peak, d.coolH, d.alert].map(safe));
  return out('ok');
}
function out(s) { return ContentService.createTextOutput(s); }
