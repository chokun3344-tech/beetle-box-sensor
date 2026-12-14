// เครื่องวัดกล่องด้วง v1 — ค่าตั้ง (แก้ที่นี่ที่เดียว)
// บอร์ด: Seeed XIAO ESP32C6  ·  FQBN esp32:esp32:XIAO_ESP32C6
#pragma once
#include <stdint.h>

#define FW_VERSION "box-1.1"

// ---- ขา (XIAO ESP32C6) ----
#define PIN_BAT      0    // D0/A0  แบ่งแรงดันแบต 1M/1M + 100nF
#define PIN_MOIST    1    // D1/A1  เซนเซอร์ความชื้นแมท capacitive v2.0 (AOUT)
#define PIN_BTN      2    // D2     ปุ่มกด (ลง GND, pull-up 100k ภายนอก) ปลุกจากหลับ
#define PIN_1WIRE   21    // D3     DS18B20 (pull-up 4.7k ไปไฟเซนเซอร์)
#define PIN_SDA     22    // D4
#define PIN_SCL     23    // D5
#define PIN_SENS_EN 18    // D10    gate P-FET AO3401: LOW = เปิดไฟเซนเซอร์ (pull-up 100k = ปิดตอนหลับ)
#define PIN_LED     15    // LED บนบอร์ด (active LOW)

// ---- จังหวะ ----
#define INTERVAL_MIN      10   // ตื่นวัดทุกกี่นาที
#define CO2_EVERY          6   // วัด CO2 ทุกกี่รอบ (6 = ทุกชั่วโมง)
#define UPLOAD_EVERY       6   // ส่งขึ้นชีตทุกกี่รอบ (6 = ทุกชั่วโมง) — แจ้งเตือนใหม่ส่งทันที
#define BUF_MAX          144   // เก็บค้างได้กี่แถวถ้าไวไฟล่ม (144 = 24 ชม.; RTC ~4 KB) — จากซิม: 48 แถวทำข้อมูลหายตอนเน็ตล่ม 12 ชม.
#define WIFI_TIMEOUT_MS 9000
#define CMD_WINDOW_MS  30000   // เปิดเครื่อง/รีเซ็ต: รอคำสั่งทาง USB กี่ ms ก่อนหลับ

// ---- เกณฑ์แจ้งเตือน (คาบูโตะญี่ปุ่น ไข่-หนอน) ----
#define T_HOT_C        28.0f   // แมทหรืออากาศ ≥ นี้ = ร้อน
#define T_COLD_C       16.0f
#define FERMENT_DT_C    3.0f   // แมทอุ่นกว่าอากาศ ≥ นี้ = แมทหมักซ้ำ (ร้อนจากข้างใน)
#define MOIST_BAND     15.0f   // ความชื้นแมทห่างจากจุด "ok" ที่คาลิเบรตไว้ เกิน ±นี้ (%) = แห้ง/แฉะ
#define CO2_WARN      2500     // ppm  อากาศถ่ายเทน้อย
#define CO2_ALERT     5000     // ppm  มีอะไรผิด (แมทหมัก/ไม่มีรูระบาย)
#define RH_HEATER_PCT  95.0f   // RH ≥ นี้ → เปิด heater SHT40 ไล่ไอน้ำ (ไม่เกินทุก 6 ชม.)
#define BAT_LOW_MV    3450
#define BAT_CUT_MV    3300     // ต่ำกว่านี้: ส่งครั้งสุดท้ายแล้วหลับยาว (ตื่นด้วยปุ่มเท่านั้น)

// ---- 1 แถวข้อมูล (เก็บใน RTC ระหว่างหลับ) ค่า NAN_I16 = ไม่มีเซนเซอร์/อ่านไม่ได้ ----
#define NAN_I16 ((int16_t)-32768)
struct Rec {
  uint32_t t;          // time() ตอนวัด (วินาที, เดินต่อระหว่าง deep sleep)
  uint32_t seq;        // ลำดับแถว (คู่กับ bootId) ให้ Apps Script ตัดแถวซ้ำเมื่อคำตอบ HTTP หาย
  int16_t  tAir;       // °C ×10   (SHT40)
  int16_t  rh;         // %  ×10
  int16_t  tMat;       // °C ×10   (DS18B20 ตัวที่ 1)
  int16_t  tMat2;      // °C ×10   (DS18B20 ตัวที่ 2 ถ้ามี)
  int16_t  moist;      // % ×10    (เทียบคาลิเบรต air/water)
  uint16_t moistMv;    // mV ดิบ
  uint16_t co2;        // ppm (0 = รอบนี้ไม่วัด)
  int32_t  lux;        // BH1750 (-1 = ไม่มี)
  uint16_t batMv;
  uint16_t alert;
};

// ---- บิตแจ้งเตือน ----
enum : uint16_t {
  AL_HOT = 1, AL_COLD = 2, AL_DRY = 4, AL_WET = 8, AL_CO2_WARN = 16, AL_CO2 = 32,
  AL_FERMENT = 64, AL_BAT = 128, AL_SENSOR = 256
};
