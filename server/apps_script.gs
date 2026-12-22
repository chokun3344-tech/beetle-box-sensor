// Apps Script ตัวเดียวของชีต "ทะเบียนด้วง" — รับงานจาก Claude Code (type:'row'), เครื่องวัดแมทหมัก (ไม่มี type)
// เครื่องวัดกล่องด้วง (type:'box') และ TempBox (type:'temp' + อีเมลเตือน)
// ติดตั้ง: ชีต > ส่วนขยาย > Apps Script > วางไฟล์นี้ > ตั้ง SECRET > Deploy > New deployment > Web app
//          Execute as: Me · Who has access: Anyone > คัดลอก URL
//          ใส่ใน Beetle-Registry\.env :  SHEET_URL=<url>  และ  SHEET_SECRET=<คำลับเดียวกัน>
//          ใส่ใน mat_meter.ino และ box_sensor\secrets.h : SCRIPT_URL / SECRET ค่าเดียวกัน
//          TempBox: เลือกฟังก์ชัน setupTempBox แล้วกด Run 1 ครั้ง (สร้างแท็บ ตั้งตัวเฝ้า ส่งอีเมลทดสอบ)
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
      put(sh, rows);
      if (fresh.length) props.setProperty(key, JSON.stringify({ boot: d.boot, seq: Math.max(...fresh.map(r => r.seq)) }));
      return out('ok ' + rows.length + '/' + (d.rows || []).length);
    } finally { lock.releaseLock(); }
  }
  if (d.type === 'temp') return tempIn(d, ss);
  // ไม่มี type = เครื่องวัดแมทหมัก
  ss.getSheetByName('หมักแมท').appendRow([new Date(), d.bin, d.tCore, d.tAir, d.dT, d.moist,
    d.nh3, d.nh3Ratio, d.phase, d.peak, d.coolH, d.alert].map(safe));
  return out('ok');
}
function out(s) { return ContentService.createTextOutput(s); }
// ต่อท้ายชีต เพิ่มแถวให้ก่อนถ้าเต็ม (เขียนเลยขอบชีต = error แล้วเครื่องวัดส่งซ้ำไม่จบ)
function put(sh, rows) {
  if (!rows.length) return;
  const at = sh.getLastRow() + 1, need = at + rows.length - 1 - sh.getMaxRows();
  if (need > 0) sh.insertRowsAfter(sh.getMaxRows(), need + 500);
  sh.getRange(at, 1, rows.length, rows[0].length).setValues(rows);
}

// ===== TempBox =====
const TEMP_LOG = 'TempBox บันทึก', TEMP_LIVE = 'TempBox สด';
const TEMP_HEAD = ['เวลา', 'เครื่อง', 'ในตู้ °C', 'แมท °C', 'ห้อง °C', 'แจ้งเตือน', 'เปิดเตือน', 'RSSI', 'fw'];
const TEMP_SILENT_MIN = 40;    // ไม่มีข้อมูลนานเท่านี้ = อีเมล "เงียบ"
const TEMP_REPEAT_H = 2;       // ร้อนอันตรายค้างอยู่ ส่งซ้ำทุกกี่ชั่วโมง
const TEMP_DO = {
  'ร้อน': 'เช็คประตูปิดสนิท พัดลมหลังตู้หมุนครบ หลังตู้ไม่ชิดผนัง',
  'ร้อนอันตราย': 'แมทใกล้ 28 °C ย้ายโหลออกไปที่เย็นกว่าถ้าแก้ไม่ได้ใน 1 ชม.',
  'เย็นค้าง': 'หัววัด W1209 อาจหลุด ถอดปลั๊กตู้ถ้ายังเย็นลงอีก',
  'หัววัดหาย': 'หัววัดของ ESP32 หลุดหรือสายขาด (ตู้ยังคุมเองด้วย W1209)',
  'ทดสอบ': 'อีเมลเตือนใช้ได้'
};
function tempGet() { return JSON.parse(PropertiesService.getScriptProperties().getProperty('temp') || '{}'); }
function tempSet(s) { PropertiesService.getScriptProperties().setProperty('temp', JSON.stringify(s)); }
function tempMail(sub, body) {
  const to = PropertiesService.getScriptProperties().getProperty('temp_mail');
  if (!to) return false;       // ยังไม่ได้ Run setupTempBox
  try { MailApp.sendEmail(to, 'TempBox: ' + sub, body); return true; }
  catch (e) { console.error(e); return false; }          // ส่งไม่ได้ = ไม่จำว่าเตือนแล้ว จะลองใหม่รอบหน้า
}
function tempIn(d, ss) {
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    const now = Date.now(), s = tempGet(), v = x => typeof x === 'number' ? x : '';
    const got = d.rows || [], fresh = got.filter(r => d.boot !== s.boot || r.seq > s.seq);
    if (!fresh.length) return out('ok 0/' + got.length);
    put(ss.getSheetByName(TEMP_LOG), fresh.map(r => [new Date(now - r.age * 1000), safe(d.id), v(r.b), v(r.m), v(r.r),
      safe(r.al || ''), d.arm ? 'เปิด' : 'ปิด', v(d.rssi), safe(d.fw)]));
    s.boot = d.boot; s.seq = Math.max(...fresh.map(r => r.seq));
    s.seen = now; s.arm = !!d.arm;
    tempSet(s);                // จำก่อนส่งอีเมล: อีเมลพังก็ไม่เกิดแถวซ้ำ
    if (!d.left) tempAlert(s, fresh[fresh.length - 1], now);      // ยังมีแถวค้าง = รอให้ถึงแถวล่าสุดก่อน
    tempSet(s);
    return out('ok ' + fresh.length + '/' + got.length);
  } finally { lock.releaseLock(); }
}
function tempAlert(s, r, now) {
  const al = String(r.al || '').split(',').filter(Boolean), was = s.al || [];
  const f = x => typeof x === 'number' ? x.toFixed(1) + ' °C' : '-';
  const body = 'ในตู้ ' + f(r.b) + ' · แมท ' + f(r.m) + ' · ห้อง ' + f(r.r) + '\n\n';
  const tips = a => a.map(x => x + ': ' + (TEMP_DO[x] || '')).join('\n');
  if (al.includes('ทดสอบ')) tempMail('ทดสอบ', body + TEMP_DO['ทดสอบ']);
  const real = al.filter(x => x !== 'ทดสอบ');
  if (!s.arm) { s.al = []; s.quiet = false; return; }
  if (s.quiet && tempMail('กลับมาส่งค่าแล้ว', body)) s.quiet = false;
  const add = real.filter(x => !was.includes(x));
  const again = real.includes('ร้อนอันตราย') && now - (s.mailed || 0) >= TEMP_REPEAT_H * 36e5;
  if (add.length || again) { if (tempMail(real.join(' + '), body + tips(real))) { s.al = real; s.mailed = now; } }
  else if (!real.length && was.length) { if (tempMail('กลับปกติ', body)) s.al = []; }
  else s.al = real;
}
// ตัวเฝ้า รันทุก 10 นาที: เครื่องเงียบ = ไฟดับ เน็ตหลุด หรือบอร์ดค้าง (บอร์ดบอกเองไม่ได้)
function tempWatch() {
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    const s = tempGet();
    if (!s.arm || s.quiet || !s.seen) return;
    const min = Math.round((Date.now() - s.seen) / 60000);
    if (min < TEMP_SILENT_MIN) return;
    if (tempMail('เงียบ ' + min + ' นาที', 'ไม่มีข้อมูลเข้า: ไฟดับ เน็ตหลุด หรือบอร์ดค้าง\nไฟดับ: อย่าเปิดประตูตู้ แมทถึง 28 °C ใน ~3–5 ชม. (ห้อง 35 °C)')) { s.quiet = true; tempSet(s); }
  } finally { lock.releaseLock(); }
}
function setupTempBox() {
  if (!SECRET) throw new Error('ตั้ง SECRET บรรทัดบนก่อน');
  const ss = SpreadsheetApp.getActive();
  if (!ss.getSheetByName(TEMP_LOG)) ss.insertSheet(TEMP_LOG).appendRow(TEMP_HEAD);
  if (!ss.getSheetByName(TEMP_LIVE)) throw new Error('ไม่เจอแท็บ ' + TEMP_LIVE);
  PropertiesService.getScriptProperties().setProperty('temp_mail', Session.getEffectiveUser().getEmail());
  ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'tempWatch').forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('tempWatch').timeBased().everyMinutes(10).create();
  if (!tempMail('ตั้งค่าเสร็จ', 'ตัวเฝ้าทำงานทุก 10 นาที · เตือนจริงเริ่มเมื่อสั่ง arm on ที่บอร์ด')) throw new Error('ส่งอีเมลไม่ได้');
}
