// DS18B20 แบบไม่ใช้ไลบรารี (OneWire 2.3.8 คอมไพล์ไม่ผ่านกับ esp32 core 3.3 บน C6)
// สาย 1-Wire: open-drain + pull-up 4.7k ภายนอก
#pragma once
#include <Arduino.h>
#include "driver/gpio.h"
#include "rom/ets_sys.h"

namespace ds18 {

static gpio_num_t pin;
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static uint8_t rom[2][8];
static int count = 0;

inline void low()     { gpio_set_level(pin, 0); }
inline void release() { gpio_set_level(pin, 1); }
inline int  level()   { return gpio_get_level(pin); }

static bool reset() {
  low(); ets_delay_us(480);
  portENTER_CRITICAL(&mux);
  release(); ets_delay_us(70);
  bool present = level() == 0;
  portEXIT_CRITICAL(&mux);
  ets_delay_us(410);
  return present;
}
static void writeBit(int b) {
  portENTER_CRITICAL(&mux);
  low(); ets_delay_us(b ? 6 : 60);
  release(); ets_delay_us(b ? 64 : 10);
  portEXIT_CRITICAL(&mux);
}
static int readBit() {
  portENTER_CRITICAL(&mux);
  low(); ets_delay_us(3);
  release(); ets_delay_us(10);
  int b = level();
  portEXIT_CRITICAL(&mux);
  ets_delay_us(53);
  return b;
}
static void writeByte(uint8_t v) { for (int i = 0; i < 8; i++) writeBit((v >> i) & 1); }
static uint8_t readByte() { uint8_t v = 0; for (int i = 0; i < 8; i++) v |= readBit() << i; return v; }

static uint8_t crc(const uint8_t* d, int n) {
  uint8_t c = 0;
  for (int i = 0; i < n; i++) {
    uint8_t x = d[i];
    for (int b = 0; b < 8; b++) { uint8_t mix = (c ^ x) & 1; c >>= 1; if (mix) c ^= 0x8C; x >>= 1; }
  }
  return c;
}

// ค้นหาอุปกรณ์บนสาย (Maxim search) เก็บสูงสุด 2 ตัว เรียงตามลำดับที่เจอ
static int search() {
  count = 0;
  uint8_t id[8] = {0};
  int lastDisc = -1;
  bool done = false;
  while (!done && count < 2) {
    if (!reset()) return count;
    writeByte(0xF0);
    int disc = -1;
    for (int bit = 0; bit < 64; bit++) {
      int a = readBit(), b = readBit();
      int dir;
      if (a && b) return count;                 // ไม่มีใครตอบ
      if (a != b) dir = a;
      else {                                    // ชนกัน: เลือกทาง
        if (bit < lastDisc) dir = (id[bit / 8] >> (bit % 8)) & 1;
        else dir = (bit == lastDisc);
        if (dir == 0) disc = bit;
      }
      if (dir) id[bit / 8] |= 1 << (bit % 8); else id[bit / 8] &= ~(1 << (bit % 8));
      writeBit(dir);
    }
    if (crc(id, 7) == id[7] && id[0] == 0x28) memcpy(rom[count++], id, 8);
    lastDisc = disc;
    if (lastDisc < 0) done = true;
  }
  return count;
}

static int begin(int gpio) {
  pin = (gpio_num_t)gpio;
  gpio_reset_pin(pin);
  gpio_set_direction(pin, GPIO_MODE_INPUT_OUTPUT_OD);
  release();
  delayMicroseconds(100);
  static bool found = false;            // ค้นหาอุปกรณ์แค่ครั้งแรกที่เจอ (ROM ไม่เปลี่ยน) — ตื่นรอบต่อไปข้าม search
  if (!found || count == 0) { search(); found = count > 0; }
  if (count && reset()) {                       // ทุกตัว 11-bit (375 ms) — ไม่เขียน EEPROM
    writeByte(0xCC); writeByte(0x4E); writeByte(0x4B); writeByte(0x46); writeByte(0x5F);
  }
  return count;
}
static void startConversion() { if (reset()) { writeByte(0xCC); writeByte(0x44); } }

static float readC(int i) {
  for (int attempt = 0; attempt < 2; attempt++) {      // CRC พลาด (สัญญาณรบกวน) → ลองใหม่ 1 ครั้งก่อนยอมแพ้
    if (i >= count || !reset()) return NAN;
    writeByte(0x55); for (int k = 0; k < 8; k++) writeByte(rom[i][k]);
    writeByte(0xBE);
    uint8_t s[9]; for (int k = 0; k < 9; k++) s[k] = readByte();
    if (crc(s, 8) != s[8]) continue;
    int16_t raw = (s[1] << 8) | s[0];
    float t = raw / 16.0f;
    if (t == 85.0f || t < -55 || t > 125) return NAN;   // 85 = ยังไม่แปลงเสร็จ/ไฟตก
    return t;
  }
  return NAN;
}
static void end() { gpio_reset_pin(pin); gpio_set_direction(pin, GPIO_MODE_INPUT); }

}  // namespace ds18
