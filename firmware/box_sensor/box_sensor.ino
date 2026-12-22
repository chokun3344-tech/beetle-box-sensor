// เครื่องวัดกล่องด้วง v1 — XIAO ESP32C6 + แบต 18650 + deep sleep
// วัด: อากาศ °C/RH (SHT40) · แมท °C (DS18B20 1–2 ตัว) · ความชื้นแมท (capacitive v2.0) · CO2 (SCD41, ทุกชม.)
//      แสง (BH1750 ถ้าเสียบ) · แรงดันแบต
// ส่ง: Apps Script ของชีต "ทะเบียนด้วง" แท็บ "เซนเซอร์กล่อง" ทุกชั่วโมง / ส่งทันทีเมื่อมีแจ้งเตือนใหม่
// คำสั่ง USB (30 วิแรกหลังเสียบ/รีเซ็ต): status id cal probes bat frc scdcfg interval send sleep help
#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <Preferences.h>
#include "esp_sleep.h"
#include "driver/gpio.h"
#include "config.h"
#include "ds18.h"
#include "google_roots.h"
#if __has_include("secrets.h")
#include "secrets.h"
#else
#warning "ไม่มี secrets.h — ใช้ค่าตัวอย่าง (คอมไพล์ได้ แต่ส่งชีตไม่ได้)"
#include "secrets.example.h"
#endif

#define SHT_ADDR 0x44
#define SCD_ADDR 0x62
#define BH_ADDR  0x23

// ---------- เก็บข้าม deep sleep ----------
RTC_DATA_ATTR uint32_t cycle = 0;
RTC_DATA_ATTR uint32_t seqNext = 0;      // ลำดับแถวถัดไป (รีเซ็ตเมื่อเปิดเครื่องใหม่ → คู่กับ bootId)
RTC_DATA_ATTR uint16_t nBuf = 0;
RTC_DATA_ATTR Rec buf[BUF_MAX];
RTC_DATA_ATTR uint16_t sentAlert = 0;     // แจ้งเตือนที่ส่งไปแล้ว (ส่งซ้ำเฉพาะตัวใหม่)
RTC_DATA_ATTR uint16_t co2Alert = 0;      // บิต CO2 จากรอบวัดล่าสุด (รอบที่ไม่วัด CO2 ใช้ค่านี้)
RTC_DATA_ATTR uint32_t lastHeater = 0;
RTC_DATA_ATTR uint8_t  wifiCh = 0;
RTC_DATA_ATTR uint8_t  wifiBssid[6];

Preferences pref;

struct Cfg {
  String id;          // รหัสกล่อง เช่น T02
  int airMv, waterMv; // คาลิเบรตความชื้นแมท (mV ตอนอยู่ในอากาศ / ในน้ำ)
  float okPct;        // ความชื้นแมทที่ "พอดี" (บีบแล้วจับตัวไม่มีน้ำหยด); <0 = ยังไม่ตั้ง
  float batK;         // ตัวคูณแบต (คาลิเบรตกับมัลติมิเตอร์)
  int interval;       // นาที
  uint16_t need;      // เซนเซอร์ที่ควรมี (บิต 1=SHT 2=DS 4=ความชื้น 8=SCD)
  bool scdCfg;        // ปิด ASC ของ SCD41 + persist แล้ว
  uint32_t bootId;    // นับการเปิดเครื่อง/รีเซ็ต (เก็บใน NVS) — ใช้คู่กับ seq ตัดแถวซ้ำฝั่งชีต
} cfg;

void loadCfg() {
  pref.begin("box", true);
  cfg.id = pref.getString("id", "T00");
  cfg.airMv = pref.getInt("air", 2600);
  cfg.waterMv = pref.getInt("water", 1200);
  cfg.okPct = pref.getFloat("ok", -1);
  cfg.batK = pref.getFloat("batk", 2.0f);
  cfg.interval = pref.getInt("intv", INTERVAL_MIN);
  cfg.need = pref.getUShort("need", 0);
  cfg.scdCfg = pref.getBool("scdcfg", false);
  cfg.bootId = pref.getUInt("boot", 0);
  pref.end();
}
void saveCfg() {
  pref.begin("box", false);
  pref.putString("id", cfg.id); pref.putInt("air", cfg.airMv); pref.putInt("water", cfg.waterMv);
  pref.putFloat("ok", cfg.okPct); pref.putFloat("batk", cfg.batK); pref.putInt("intv", cfg.interval);
  pref.putUShort("need", cfg.need); pref.putBool("scdcfg", cfg.scdCfg); pref.putUInt("boot", cfg.bootId);
  pref.end();
}

// ---------- ไฟเซนเซอร์ ----------
void sensorsOn() {
  pinMode(PIN_SENS_EN, OUTPUT); digitalWrite(PIN_SENS_EN, LOW);
  delay(40);                                  // SCD41 พร้อมหลังจ่ายไฟ ≤30 ms
  Wire.begin(PIN_SDA, PIN_SCL); Wire.setClock(100000);
  ds18::begin(PIN_1WIRE);
}
void sensorsOff() {
  Wire.end();
  for (int p : {PIN_SDA, PIN_SCL, PIN_1WIRE, PIN_MOIST}) pinMode(p, INPUT);   // ไม่จ่ายย้อนเข้าเซนเซอร์ที่ดับ
  digitalWrite(PIN_SENS_EN, HIGH); pinMode(PIN_SENS_EN, INPUT);              // pull-up 100k ค้างให้ดับตอนหลับ
}

// ---------- I2C แบบ Sensirion ----------
uint8_t crc8(const uint8_t* d, int n) {
  uint8_t c = 0xFF;
  for (int i = 0; i < n; i++) { c ^= d[i]; for (int b = 0; b < 8; b++) c = (c & 0x80) ? (c << 1) ^ 0x31 : (c << 1); }
  return c;
}
bool present(uint8_t a) { Wire.beginTransmission(a); return Wire.endTransmission() == 0; }
bool cmd16(uint8_t a, uint16_t c) {
  Wire.beginTransmission(a); Wire.write(c >> 8); Wire.write(c & 0xFF); return Wire.endTransmission() == 0;
}
bool cmd16arg(uint8_t a, uint16_t c, uint16_t arg) {
  uint8_t d[2] = {(uint8_t)(arg >> 8), (uint8_t)(arg & 0xFF)};
  Wire.beginTransmission(a); Wire.write(c >> 8); Wire.write(c & 0xFF);
  Wire.write(d, 2); Wire.write(crc8(d, 2)); return Wire.endTransmission() == 0;
}
bool readWords(uint8_t a, uint16_t* w, int n) {
  if (Wire.requestFrom((uint8_t)a, (size_t)(n * 3)) != (size_t)(n * 3)) return false;
  for (int i = 0; i < n; i++) {
    uint8_t d[3]; for (int k = 0; k < 3; k++) d[k] = Wire.read();
    if (crc8(d, 2) != d[2]) return false;
    w[i] = (d[0] << 8) | d[1];
  }
  return true;
}

// SHT40: คำสั่ง 1 ไบต์
bool sht40(float& t, float& rh, uint8_t c = 0xFD, int waitMs = 10) {
  Wire.beginTransmission(SHT_ADDR); Wire.write(c);
  if (Wire.endTransmission() != 0) return false;
  delay(waitMs);
  uint16_t w[2]; if (!readWords(SHT_ADDR, w, 2)) return false;
  t = -45 + 175.0f * w[0] / 65535.0f;
  rh = constrain(-6 + 125.0f * w[1] / 65535.0f, 0.0f, 100.0f);
  return true;
}

// รอแบบประหยัดไฟ (light sleep) ถ้าไม่ได้คุยกับ USB อยู่
bool usbMode = false;
void nap(uint32_t ms) {
  if (usbMode || ms < 200) { delay(ms); return; }
  gpio_hold_en((gpio_num_t)PIN_SENS_EN);
  esp_sleep_enable_timer_wakeup((uint64_t)ms * 1000);
  esp_light_sleep_start();
  gpio_hold_dis((gpio_num_t)PIN_SENS_EN);
}

// SCD41 single shot: ต้องทิ้งค่าแรกหลังจ่ายไฟ → ยิง 2 ครั้ง (~10 วิ)
int scd41Co2() {
  uint16_t w[3]; int co2 = -1;
  for (int k = 0; k < 2; k++) {
    if (!cmd16(SCD_ADDR, 0x219D)) return -1;
    nap(5100);
    if (!cmd16(SCD_ADDR, 0xEC05)) return -1;
    delay(2);
    if (!readWords(SCD_ADDR, w, 3)) return -1;
    co2 = w[0];
  }
  return co2;
}
// ปิด ASC (ในกล่องไม่เคยเจออากาศ 400 ppm → ASC จะเพี้ยน) + offset อุณหภูมิ 0 → เขียนลง EEPROM เซนเซอร์ครั้งเดียว
bool scd41Config() {
  if (!present(SCD_ADDR)) return false;
  cmd16(SCD_ADDR, 0x3F86); delay(500);                 // stop periodic (กันค้าง)
  bool ok = cmd16arg(SCD_ADDR, 0x2416, 0x0000); delay(2);
  ok &= cmd16arg(SCD_ADDR, 0x241D, 0x0000); delay(2);
  ok &= cmd16(SCD_ADDR, 0x3615); delay(800);           // persist_settings
  return ok;
}
// Forced recalibration: วางเครื่องนอกอาคาร/ริมหน้าต่างเปิด 3 นาที แล้วสั่ง frc 420
void scd41Frc(int ppm) {
  Serial.println("FRC: เริ่มวัดต่อเนื่อง 3 นาที — วางในอากาศนอกห้อง/ริมหน้าต่างเปิด ห้ามหายใจใส่");
  cmd16(SCD_ADDR, 0x21B1);
  uint32_t t0 = millis();
  while (millis() - t0 < 185000) {
    delay(5000);
    uint16_t w[3];
    if (!cmd16(SCD_ADDR, 0xEC05)) continue;
    delay(2);
    if (readWords(SCD_ADDR, w, 3)) Serial.printf("  CO2 %u ppm\n", w[0]);
  }
  cmd16(SCD_ADDR, 0x3F86); delay(500);
  cmd16arg(SCD_ADDR, 0x362F, ppm); delay(410);
  uint16_t r;
  if (readWords(SCD_ADDR, &r, 1) && r != 0xFFFF) Serial.printf("FRC สำเร็จ แก้ %+d ppm\n", (int)r - 0x8000);
  else Serial.println("FRC ล้มเหลว");
}

int32_t bh1750() {
  if (!present(BH_ADDR)) return -1;
  Wire.beginTransmission(BH_ADDR); Wire.write(0x01); Wire.endTransmission();
  Wire.beginTransmission(BH_ADDR); Wire.write(0x20); Wire.endTransmission();
  delay(180);
  if (Wire.requestFrom((uint8_t)BH_ADDR, (size_t)2) != 2) return -1;
  uint16_t raw = (Wire.read() << 8) | Wire.read();
  return lroundf(raw / 1.2f);
}

int avgMv(int pin, int n = 16) { long s = 0; for (int i = 0; i < n; i++) s += analogReadMilliVolts(pin); return s / n; }
int batMv() { return lroundf(avgMv(PIN_BAT) * cfg.batK); }
float moistPct(int mv) { return constrain(100.0f * (cfg.airMv - mv) / (float)(cfg.airMv - cfg.waterMv), 0.0f, 100.0f); }
int16_t i10(float v) { return isnan(v) ? NAN_I16 : (int16_t)lroundf(v * 10); }

// ---------- วัด 1 รอบ ----------
uint16_t detected = 0;   // บิตเหมือน cfg.need
Rec measure(bool withCo2, bool heat = true) {          // heat=false: คำสั่ง status ห้ามเปิด heater
  Rec r; r.t = time(nullptr); r.seq = 0; r.co2 = 0; r.lux = -1; r.alert = 0;
  detected = 0;
  sensorsOn();
  int nDs = ds18::count;
  if (nDs) { ds18::startConversion(); detected |= 2; }
  uint32_t convStart = millis();

  float tA = NAN, rh = NAN;
  if (sht40(tA, rh)) detected |= 1;
  r.lux = bh1750();
  if (present(SCD_ADDR)) detected |= 8;

  while (millis() - convStart < 400) delay(5);          // DS18B20 11-bit 375 ms + ให้เซนเซอร์ความชื้นนิ่ง
  float tM = ds18::readC(0);
  float tM2 = ds18::readC(1);
  int mv = avgMv(PIN_MOIST, 32);
  if (mv > 300 && mv < 3200) detected |= 4;            // หลุด/ขาดจะอ่านได้ ~0 หรือเต็มสเกล

  // heater SHT40 ไล่ไอน้ำ (ใช้ค่าก่อนเปิด heater) ไม่เกินทุก 6 ชม.
  if (heat && !isnan(rh) && rh >= RH_HEATER_PCT && r.t - lastHeater > 6 * 3600) {
    float a, b; sht40(a, b, 0x39, 1100); lastHeater = r.t;
  }
  if (withCo2 && (detected & 8)) {
    int c = scd41Co2();
    r.co2 = c > 0 ? c : 0;
    co2Alert = c >= CO2_ALERT ? AL_CO2 : c >= CO2_WARN ? AL_CO2_WARN : 0;
  }
  r.batMv = batMv();
  sensorsOff();

  r.tAir = i10(tA); r.rh = i10(rh); r.tMat = i10(tM); r.tMat2 = i10(tM2);
  r.moistMv = mv;
  r.moist = (detected & 4) ? i10(moistPct(mv)) : NAN_I16;

  // แจ้งเตือน
  float hi = max(isnan(tA) ? -99.0f : tA, isnan(tM) ? -99.0f : tM);
  float lo = min(isnan(tA) ? 99.0f : tA, isnan(tM) ? 99.0f : tM);
  if (hi >= T_HOT_C) r.alert |= AL_HOT;
  if (lo <= T_COLD_C) r.alert |= AL_COLD;
  if (!isnan(tA) && !isnan(tM) && tM - tA >= FERMENT_DT_C) r.alert |= AL_FERMENT;
  if (cfg.okPct >= 0 && (detected & 4)) {
    float p = moistPct(mv);
    if (p < cfg.okPct - MOIST_BAND) r.alert |= AL_DRY;
    if (p > cfg.okPct + MOIST_BAND) r.alert |= AL_WET;
  }
  r.alert |= co2Alert;
  if (r.batMv < BAT_LOW_MV) r.alert |= AL_BAT;
  if ((cfg.need & ~detected) & 0x0F) r.alert |= AL_SENSOR;
  return r;
}

String alertText(uint16_t a) {
  static const char* n[] = {"ร้อน", "เย็น", "แมทแห้ง", "แมทแฉะ", "CO2สูง", "CO2สูงมาก", "แมทหมักซ้ำ", "แบตต่ำ", "เซนเซอร์หาย"};
  String s;
  for (int i = 0; i < 9; i++) if (a & (1 << i)) { if (s.length()) s += ","; s += n[i]; }
  return s;
}
void printRec(const Rec& r) {
  auto f = [](int16_t v) { return v == NAN_I16 ? String("-") : String(v / 10.0f, 1); };
  Serial.printf("อากาศ %s°C %s%% | แมท %s°C %s°C | ความชื้นแมท %s%% (%u mV) | CO2 %u | แสง %ld lx | แบต %.2f V | %s\n",
                f(r.tAir).c_str(), f(r.rh).c_str(), f(r.tMat).c_str(), f(r.tMat2).c_str(), f(r.moist).c_str(),
                r.moistMv, r.co2, (long)r.lux, r.batMv / 1000.0f, alertText(r.alert).c_str());
}
void push(Rec r) {
  r.seq = seqNext++;
  if (nBuf >= BUF_MAX) { memmove(buf, buf + 1, sizeof(Rec) * (BUF_MAX - 1)); nBuf = BUF_MAX - 1; }
  buf[nBuf++] = r;
}

// ---------- ส่งขึ้นชีต ----------
String jnum(int16_t v) { return v == NAN_I16 ? String("null") : String(v / 10.0f, 1); }
bool upload() {
  if (!nBuf) return true;
  if (cfg.id == "T00") { Serial.println("ยังไม่ตั้งรหัสกล่อง — พิมพ์ 'id T02' ก่อน (ไม่ส่ง กันลงแถวผิดกล่อง)"); return false; }
  WiFi.mode(WIFI_STA);
  if (wifiCh) WiFi.begin(WIFI_SSID, WIFI_PASS, wifiCh, wifiBssid); else WiFi.begin(WIFI_SSID, WIFI_PASS);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < WIFI_TIMEOUT_MS) delay(50);
  if (WiFi.status() != WL_CONNECTED) {
    wifiCh = 0;                                         // รอบหน้าสแกนใหม่
    WiFi.disconnect(true); WiFi.mode(WIFI_OFF);
    Serial.println("ไวไฟไม่ติด — เก็บค้างไว้ส่งรอบหน้า");
    return false;
  }
  wifiCh = WiFi.channel(); memcpy(wifiBssid, WiFi.BSSID(), 6);

  // ซิงก์เวลาจริงก่อน: อายุแถว (age) = เวลาส่ง − เวลาวัด ต้องมาจากเวลาที่ถูกต้อง (เดิมไม่ได้ sync เลย)
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  uint32_t tn = millis();
  while (time(nullptr) < 1700000000 && millis() - tn < 5000) delay(100);
  if (time(nullptr) < 1700000000) {
    WiFi.disconnect(true); WiFi.mode(WIFI_OFF);
    Serial.println("NTP ไม่ตอบ — ไม่ส่ง เก็บค้างไว้รอบหน้า");
    return false;
  }
  uint32_t now = time(nullptr);
  String j; j.reserve(160 + nBuf * 150);
  j += "{\"type\":\"box\",\"secret\":\""; j += SECRET; j += "\",\"id\":\""; j += cfg.id;
  j += "\",\"fw\":\"" FW_VERSION "\",\"boot\":"; j += cfg.bootId; j += ",\"rssi\":"; j += (int)WiFi.RSSI(); j += ",\"rows\":[";
  int nSkip = 0;   // วัดก่อน NTP ซิงก์ (บูตแรก/หลังไฟดับ): เวลาวัดเป็นเวลาเครื่อง ไม่ใช่ epoch → ใช้ age 0 (ส่งทันทีในรอบเดียวกัน คลาดแค่วินาที)
  for (int i = 0; i < nBuf; i++) {
    const Rec& r = buf[i];
    if (i) j += ",";
    if (r.t < 1700000000) nSkip++;
    j += "{\"seq\":"; j += r.seq; j += ",\"age\":"; j += (r.t < 1700000000 ? 0 : now - r.t);
    j += ",\"tA\":" + jnum(r.tAir) + ",\"rh\":" + jnum(r.rh) + ",\"tM\":" + jnum(r.tMat) + ",\"tM2\":" + jnum(r.tMat2);
    j += ",\"mo\":" + jnum(r.moist) + ",\"mv\":" + String(r.moistMv);
    j += ",\"co2\":" + (r.co2 ? String(r.co2) : String("null"));
    j += ",\"lux\":" + (r.lux >= 0 ? String(r.lux) : String("null"));
    j += ",\"bat\":" + String(r.batMv / 1000.0f, 2) + ",\"al\":\"" + alertText(r.alert) + "\"}";
  }
  j += "]}";
  if (nSkip) Serial.printf("แถวที่วัดก่อนซิงก์เวลา %d แถว: ใช้ age 0\n", nSkip);

  WiFiClientSecure cli; cli.setCACert(GOOGLE_ROOTS);           // ตรวจใบรับรอง (ต้องซิงก์ NTP ก่อน — ทำแล้วข้างบน) ไม่ผ่าน = ไม่ส่ง SECRET
  HTTPClient http; http.setFollowRedirects(HTTPC_FORCE_FOLLOW_REDIRECTS);   // 302 → GET ไปรับผล (ไม่ POST ซ้ำ)
  http.setTimeout(8000);
  http.begin(cli, SCRIPT_URL); http.addHeader("Content-Type", "application/json");
  int code = http.POST(j);
  String resp = (code > 0) ? http.getString() : String();   // ต้องได้ "ok ..." จาก Apps Script จึงถือว่าส่งแล้ว
  if (code < 0) {                                            // ต่อไม่ติด: แยกให้ออกว่าเน็ต/TLS (ข้อมูลยังอยู่ในบัฟเฟอร์ ส่งใหม่รอบหน้า)
    char e[96] = ""; int te = cli.lastError(e, sizeof(e));
    if (te) Serial.printf("TLS ผิดพลาด %d: %s\n", te, e);
  }
  http.end();
  WiFi.disconnect(true); WiFi.mode(WIFI_OFF);
  bool ok = (code == 200) && resp.startsWith("ok");          // HTTP 200 แต่ body เป็นหน้า error = ไม่สำเร็จ (ไม่ล้างบัฟเฟอร์)
  Serial.printf("ส่งชีต %d แถว: HTTP %d · %s\n", nBuf, code, resp.c_str());
  if (ok) {
    uint16_t a = 0; for (int i = 0; i < nBuf; i++) a |= buf[i].alert;   // จำทุกแจ้งเตือนในชุดที่ส่ง ไม่ใช่แค่แถวสุดท้าย
    sentAlert = a; nBuf = 0;
  }
  return ok;
}

// ---------- LED ----------
void blink(int n, int on, int off) {
  pinMode(PIN_LED, OUTPUT);
  for (int i = 0; i < n; i++) { digitalWrite(PIN_LED, LOW); delay(on); digitalWrite(PIN_LED, HIGH); delay(off); }
}

// ---------- หลับ ----------
void goSleep(bool buttonOnly = false) {
  sensorsOff();
  pinMode(PIN_LED, INPUT);
  esp_sleep_enable_ext1_wakeup(1ULL << PIN_BTN, ESP_EXT1_WAKEUP_ANY_LOW);
  if (!buttonOnly) esp_sleep_enable_timer_wakeup((uint64_t)cfg.interval * 60ULL * 1000000ULL);
  Serial.flush();
  esp_deep_sleep_start();
}

// ---------- คำสั่ง USB ----------
void help() {
  Serial.println(
    "status | id T02 | cal air | cal water | cal ok | probes | bat 3.95 | frc 420 | scdcfg | interval 10 | send | need clear | sleep");
}
void status() {
  Serial.printf("[%s] กล่อง %s ตื่นทุก %d นาที · ค้างส่ง %u แถว\n", FW_VERSION, cfg.id.c_str(), cfg.interval, nBuf);
  Serial.printf("คาลิเบรตแมท air %d mV water %d mV ok %.0f%% · แบต x%.3f · SCD41 ตั้งค่า %s\n",
                cfg.airMv, cfg.waterMv, cfg.okPct, cfg.batK, cfg.scdCfg ? "แล้ว" : "ยัง");
  Rec r = measure(false, false);
  Serial.printf("เจอ: SHT40 %s · DS18B20 %s · ความชื้นแมท %s · SCD41 %s · BH1750 %s\n",
                detected & 1 ? "✓" : "✗", detected & 2 ? "✓" : "✗", detected & 4 ? "✓" : "✗", detected & 8 ? "✓" : "✗",
                r.lux >= 0 ? "✓" : "-");
  printRec(r);
}
bool handle(String c) {
  c.trim();
  if (!c.length()) return false;
  if (c == "help") help();
  else if (c == "status") status();
  else if (c.startsWith("id ")) { cfg.id = c.substring(3); cfg.id.trim(); saveCfg(); Serial.println("ตั้งรหัสกล่อง " + cfg.id); }
  else if (c.startsWith("cal ")) {
    sensorsOn(); delay(400); int mv = avgMv(PIN_MOIST, 64); sensorsOff();
    String w = c.substring(4);
    if (w == "air") cfg.airMv = mv;
    else if (w == "water") cfg.waterMv = mv;
    else if (w == "ok") cfg.okPct = moistPct(mv);
    else { Serial.println("cal air|water|ok"); return true; }
    saveCfg(); Serial.printf("cal %s = %d mV (ok = %.0f%%)\n", w.c_str(), mv, cfg.okPct);
  }
  else if (c == "probes") {
    sensorsOn(); int n = ds18::count;
    for (int i = 0; i < n; i++) {
      Serial.printf("DS18B20 #%d: ", i + 1); for (int k = 0; k < 8; k++) Serial.printf("%02X", ds18::rom[i][k]); Serial.println();
    }
    Serial.printf("รวม %d ตัว (#1 = tM, #2 = tM2 เรียงตามที่อยู่บนสาย)\n", n); sensorsOff();
  }
  else if (c.startsWith("bat ")) {
    float real = c.substring(4).toFloat();
    int adc = avgMv(PIN_BAT, 64);
    if (real > 2.5f && real < 4.4f && adc > 500) { cfg.batK = real * 1000 / adc; saveCfg(); Serial.printf("batK = %.4f\n", cfg.batK); }
  }
  else if (c.startsWith("frc")) { sensorsOn(); scd41Frc(c.length() > 4 ? c.substring(4).toInt() : 420); sensorsOff(); }
  else if (c == "scdcfg") { sensorsOn(); cfg.scdCfg = scd41Config(); sensorsOff(); saveCfg(); Serial.println(cfg.scdCfg ? "SCD41 ok" : "SCD41 ไม่ตอบ"); }
  else if (c.startsWith("interval ")) { cfg.interval = constrain(c.substring(9).toInt(), 1, 120); saveCfg(); Serial.printf("ทุก %d นาที\n", cfg.interval); }
  else if (c == "send") { Rec r = measure(true); printRec(r); push(r); upload(); }
  // (หมายเหตุ: "need clear" อยู่ด้านบนแล้ว)
  else if (c == "need clear") { cfg.need = detected; saveCfg(); Serial.printf("need = %u (เซนเซอร์ที่เจอตอนนี้)\n", cfg.need); }
  else if (c == "sleep") return true;
  else help();
  return false;
}

// ---------- main ----------
void setup() {
  setCpuFrequencyMhz(80);
  pinMode(PIN_SENS_EN, INPUT);                       // ดับไว้ก่อน (pull-up ภายนอก)
  loadCfg();
  esp_sleep_wakeup_cause_t why = esp_sleep_get_wakeup_cause();

  if (why == ESP_SLEEP_WAKEUP_TIMER) {               // งานปกติ: วัด → (ส่ง) → หลับ
    cycle++;
    bool co2 = (cycle % CO2_EVERY) == 0;
    Rec r = measure(co2);
    push(r);
    bool fresh = r.alert & ~sentAlert;
    if (fresh || (cycle % UPLOAD_EVERY) == 0 || nBuf >= BUF_MAX - 2 || r.batMv < BAT_CUT_MV) upload();
    goSleep(r.batMv < BAT_CUT_MV);
  }

  if (why == ESP_SLEEP_WAKEUP_EXT1) {                // กดปุ่ม: วัดครบ + ส่งทันที + ไฟบอกผล
    Rec r = measure(true); push(r);
    bool ok = upload();
    if (!ok) blink(10, 60, 60); else if (r.alert) blink(3, 150, 250); else blink(1, 800, 100);
    goSleep();
  }

  // เปิดเครื่อง/รีเซ็ต: ตรวจเซนเซอร์ + รอคำสั่ง USB
  cfg.bootId++; saveCfg();                           // seq เริ่ม 0 ใหม่ → bootId ใหม่กันชนกับแถวเก่า
  usbMode = true;
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n== เครื่องวัดกล่องด้วง " FW_VERSION " ==");
  sensorsOn();
  if (!cfg.scdCfg && present(SCD_ADDR)) cfg.scdCfg = scd41Config();
  sensorsOff();
  status(); help();
  cfg.need |= detected; saveCfg();                   // เซนเซอร์ที่เคยเจอ = ต้องมีตลอด (ไม่ลดเองเมื่อหลุดตอนบูต; ล้างด้วย "need clear")
  Serial.printf("รอคำสั่ง %d วิ (พิมพ์ sleep เพื่อเริ่มเลย)\n", CMD_WINDOW_MS / 1000);
  uint32_t t0 = millis(); String line;
  pinMode(PIN_LED, OUTPUT);
  while (millis() - t0 < CMD_WINDOW_MS) {
    digitalWrite(PIN_LED, (millis() / 500) % 2);
    while (Serial.available()) {
      char ch = Serial.read();
      if (ch == '\n' || ch == '\r') { if (handle(line)) t0 = millis() - CMD_WINDOW_MS; else if (line.length()) t0 = millis(); line = ""; }
      else line += ch;
    }
    delay(10);
  }
  usbMode = false;
  cycle = 0;
  Rec r = measure(true); printRec(r); push(r); upload();
  goSleep();
}

void loop() {}
