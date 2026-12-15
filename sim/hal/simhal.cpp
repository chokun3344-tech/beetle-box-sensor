// ตัวจำลองฮาร์ดแวร์: เซนเซอร์ตามดาต้าชีต (SHT40, SCD41, BH1750, DS18B20 ระดับบิต) + ADC + WiFi/HTTP + sleep
#include <fstream>
#include <sstream>
#include <random>
#include "simhal.h"

Sim SIM; SerialSim Serial; TwoWire Wire; WiFiSim WiFi;
static std::mt19937 rng(1234);
static double noise(double a) { std::uniform_real_distribution<double> d(-a, a); return d(rng); }
static std::map<std::string, std::string> kv(const std::string& path) {
  std::map<std::string, std::string> m; std::ifstream f(path); std::string l;
  while (std::getline(f, l)) { auto p = l.find('='); if (p != std::string::npos) m[l.substr(0, p)] = l.substr(p + 1); }
  return m;
}
static void save_kv(const std::string& path, const std::map<std::string, std::string>& m) {
  std::ofstream f(path); for (auto& [k, v] : m) f << k << "=" << v << "\n";
}
static std::string P(const char* n) { return SIM.dir + "/" + n; }
static std::map<std::string, std::string> DEV;       // สถานะถาวรของอุปกรณ์ (EEPROM เซนเซอร์)
static std::map<std::string, std::string> FLAGS;     // ผลตรวจระหว่างรัน
static void flag(const std::string& k, const std::string& v = "1") { FLAGS[k] = v; }
static uint8_t crc_s(const uint8_t* d, int n) { uint8_t c = 0xFF; for (int i = 0; i < n; i++) { c ^= d[i]; for (int b = 0; b < 8; b++) c = (c & 0x80) ? (c << 1) ^ 0x31 : (c << 1); } return c; }
static void push_word(std::vector<uint8_t>& o, uint16_t w) { uint8_t d[2] = {(uint8_t)(w >> 8), (uint8_t)w}; o.push_back(d[0]); o.push_back(d[1]); o.push_back(crc_s(d, 2)); }

// ---------------- SHT40 ----------------
struct SHT40 : I2CDev {
  double ready = 1e30; double T = 0, RH = 0; bool heated = false; double heated_at = -1e30;
  bool write(const std::vector<uint8_t>& d) override {
    if (d.size() != 1) return false;
    if (d[0] == 0xFD) { ready = SIM.now_us + 8300; T = SIM.airT + noise(0.05); RH = SIM.rh + noise(0.3);
      if (SIM.now_us - heated_at < 30e6) { T += 8; RH -= 20; flag("sht_read_while_hot"); } return true; }
    if (d[0] == 0x39) { ready = SIM.now_us + 1.1e6; SIM.sht_heat_until = SIM.now_us + 1e6; heated_at = SIM.now_us; T = SIM.airT + 30; RH = 20; return true; }
    return false;
  }
  bool read(std::vector<uint8_t>& o, size_t n) override {
    if (SIM.now_us < ready || n != 6) return false;
    double rh = std::min(std::max(RH, 0.0), 100.0);
    push_word(o, (uint16_t)std::lround((T + 45) / 175.0 * 65535)); push_word(o, (uint16_t)std::lround((rh + 6) / 125.0 * 65535));
    ready = 1e30; return true;
  }
};
// ---------------- SCD41 ----------------
struct SCD41 : I2CDev {
  bool asc = true; uint16_t toff = 0; bool first = true; double ready = 1e30; bool have = false; bool periodic = false;
  double started = 0, stopped = -1e30; uint16_t last = 0; int frc_resp = -1; double nack_until = 0;
  void power_on() { asc = DEV.count("scd_asc") ? DEV["scd_asc"] == "1" : true; toff = DEV.count("scd_toff") ? std::stoi(DEV["scd_toff"]) : 1495; first = true; have = false; periodic = false; }
  bool write(const std::vector<uint8_t>& d) override {
    if (SIM.now_us < nack_until) { flag("scd_cmd_during_busy"); return false; }
    if (d.size() != 2 && d.size() != 5) return false;
    uint16_t c = (d[0] << 8) | d[1];
    if (d.size() == 5 && crc_s(&d[2], 2) != d[4]) { flag("scd_bad_crc_arg"); return false; }
    uint16_t arg = d.size() == 5 ? (d[2] << 8) | d[3] : 0;
    last = c;
    switch (c) {
      case 0x219D: if (periodic) return false; ready = SIM.now_us + 5000e3; SIM.scd_busy_until = ready; have = true; return true;
      case 0xEC05: return true;
      case 0x2416: if (periodic) return false; asc = arg != 0; return true;
      case 0x241D: if (periodic) return false; toff = arg; return true;
      case 0x3615: if (periodic) return false; DEV["scd_asc"] = asc ? "1" : "0"; DEV["scd_toff"] = std::to_string(toff);
                   DEV["scd_eeprom_writes"] = std::to_string(DEV.count("scd_eeprom_writes") ? std::stoi(DEV["scd_eeprom_writes"]) + 1 : 1);
                   nack_until = SIM.now_us + 800e3; return true;
      case 0x3F86: if (periodic) { periodic = false; stopped = SIM.now_us; } nack_until = SIM.now_us + 500e3; return true;
      case 0x21B1: periodic = true; started = SIM.now_us; ready = SIM.now_us + 5000e3; have = true; return true;
      case 0x362F: frc_resp = (!periodic && SIM.now_us - stopped >= 500e3 && stopped - started >= 180e6 && arg > 300 && arg < 2000) ? 0x8000 + 12 : 0xFFFF;
                   nack_until = SIM.now_us + 400e3; return true;
    }
    return false;
  }
  bool read(std::vector<uint8_t>& o, size_t n) override {
    if (SIM.now_us < nack_until) return false;
    if (last == 0x362F && n == 3) { push_word(o, (uint16_t)frc_resp); return true; }
    if (last != 0xEC05 || n != 9) return false;
    if (!have || SIM.now_us < ready) return false;
    double co2 = first ? 5321 : SIM.co2 + noise(15);      // ค่าแรกหลังจ่ายไฟ = ขยะ (ต้องทิ้ง)
    if (!first) DEV["scd_valid_reads"] = std::to_string(DEV.count("scd_valid_reads") ? std::stoi(DEV["scd_valid_reads"]) + 1 : 1);
    first = false;
    push_word(o, (uint16_t)std::lround(co2)); push_word(o, (uint16_t)std::lround((SIM.airT + 45) / 175 * 65535)); push_word(o, (uint16_t)std::lround(SIM.rh / 100 * 65535));
    if (periodic) ready = SIM.now_us + 5000e3; else have = false;
    return true;
  }
};
// ---------------- BH1750 ----------------
struct BH1750 : I2CDev {
  bool on = false; double ready = 1e30;
  bool write(const std::vector<uint8_t>& d) override {
    if (d.size() != 1) return false;
    if (d[0] == 0x01) { on = true; return true; }
    if (d[0] == 0x20) { if (!on) return true; ready = SIM.now_us + 120e3 + 60e3 * 0.5; return true; }
    return false;
  }
  bool read(std::vector<uint8_t>& o, size_t n) override {
    if (n != 2) return false;
    uint16_t raw = SIM.now_us < ready ? 0 : (uint16_t)std::lround(SIM.lux * 1.2);
    if (SIM.now_us < ready) flag("bh_read_early");
    o.push_back(raw >> 8); o.push_back(raw & 0xFF); return true;
  }
};
static SHT40 sht; static SCD41 scd; static BH1750 bh;

// ---------------- DS18B20 ระดับบิต ----------------
struct DS {
  uint8_t rom[8]; double* T; bool present = true;
  // state
  enum { IDLE, ROMCMD, SEARCH, MATCH, FUNC, TX, RXW, DEAD } st = DEAD;
  int bits = 0; uint64_t acc = 0; int sbit = 0, sphase = 0; bool selected = false;
  std::vector<int> txq; size_t txi = 0; int rxn = 0; uint8_t pad[9]; double conv_end = -1; double conv_T = 85; uint8_t cfg = 0x7F;
  double hold_until = -1; bool slot_tx = false;
  void power_on() { pad[0] = 0x50; pad[1] = 0x05; pad[2] = 0x4B; pad[3] = 0x46; cfg = 0x7F; conv_T = 85; conv_end = -1; st = DEAD; }
  int bitof(int i) const { return (rom[i / 8] >> (i % 8)) & 1; }
};
static uint8_t crc_m(const uint8_t* d, int n) { uint8_t c = 0; for (int i = 0; i < n; i++) { uint8_t x = d[i]; for (int b = 0; b < 8; b++) { uint8_t m = (c ^ x) & 1; c >>= 1; if (m) c ^= 0x8C; x >>= 1; } } return c; }
static std::vector<DS> dss;
static bool m_low = false; static double fall_at = 0; static int ow_mode = 0;
static const int PIN_OW = 21, PIN_EN = 18, PIN_LED_ = 15, PIN_BAT_ = 0, PIN_MO = 1;
static double ds_hold_us = 25;     // DS18B20 ปล่อยสายหลังขอบตก 15–60 µs (ทดสอบทั้ง 15 และ 45)
static void ds_fill_pad(DS& d) {
  int res = (d.cfg >> 5) & 3;                       // 0=9bit..3=12bit
  int raw = (int)std::lround(d.conv_T * 16);
  raw &= ~((1 << (3 - res)) - 1);
  d.pad[0] = raw & 0xFF; d.pad[1] = (raw >> 8) & 0xFF; d.pad[4] = d.cfg; d.pad[5] = 0xFF; d.pad[6] = 0x0C; d.pad[7] = 0x10; d.pad[8] = crc_m(d.pad, 8);
}
static void ds_byte_tx(DS& d, const uint8_t* b, int n) { d.txq.clear(); d.txi = 0; for (int i = 0; i < n; i++) for (int k = 0; k < 8; k++) d.txq.push_back((b[i] >> k) & 1); d.st = DS::TX; }
static void ds_got_bit(DS& d, int bit) {
  switch (d.st) {
    case DS::ROMCMD: d.acc |= (uint64_t)bit << d.bits; if (++d.bits == 8) { int c = (int)d.acc; d.bits = 0; d.acc = 0;
        if (c == 0xF0) { d.st = DS::SEARCH; d.sbit = 0; d.sphase = 0; }
        else if (c == 0x55) { d.st = DS::MATCH; }
        else if (c == 0xCC) { d.selected = true; d.st = DS::FUNC; }
        else d.st = DS::DEAD; } break;
    case DS::MATCH: d.acc |= (uint64_t)bit << d.bits; if (++d.bits == 64) { uint64_t r; memcpy(&r, d.rom, 8); d.selected = (d.acc == r); d.bits = 0; d.acc = 0; d.st = d.selected ? DS::FUNC : DS::DEAD; } break;
    case DS::SEARCH: /* phase 2 = master writes direction */ if (bit != d.bitof(d.sbit)) { d.st = DS::DEAD; break; }
        d.sphase = 0; if (++d.sbit == 64) d.st = DS::DEAD; break;
    case DS::FUNC: d.acc |= (uint64_t)bit << d.bits; if (++d.bits == 8) { int c = (int)d.acc; d.bits = 0; d.acc = 0;
        if (c == 0x44) { int res = (d.cfg >> 5) & 3; double t = 93.75e3 * (1 << res); d.conv_end = SIM.now_us + t; d.conv_T = *d.T; SIM.ds_busy_until = std::max(SIM.ds_busy_until, d.conv_end); d.st = DS::DEAD; }
        else if (c == 0xBE) { if (d.conv_end > SIM.now_us) flag("ds_read_before_conv_done"); ds_fill_pad(d); if (d.conv_end > SIM.now_us) { d.pad[0] = 0x50; d.pad[1] = 0x05; d.pad[8] = crc_m(d.pad, 8); } ds_byte_tx(d, d.pad, 9); }
        else if (c == 0x4E) { d.st = DS::RXW; d.rxn = 0; }
        else d.st = DS::DEAD; } break;
    case DS::RXW: d.acc |= (uint64_t)bit << d.bits; if (++d.bits == 24) { d.pad[2] = d.acc & 0xFF; d.pad[3] = (d.acc >> 8) & 0xFF; d.cfg = ((d.acc >> 16) & 0x60) | 0x1F; d.bits = 0; d.acc = 0; d.st = DS::DEAD; } break;
    default: break;
  }
}
static bool ds_tx_mode(DS& d) { return d.st == DS::TX || (d.st == DS::SEARCH && d.sphase < 2); }
static int ds_next_tx(DS& d) {
  if (d.st == DS::TX) { int b = d.txi < d.txq.size() ? d.txq[d.txi] : 1; if (++d.txi >= d.txq.size()) d.st = DS::DEAD; return b; }
  int b = d.bitof(d.sbit); int r = d.sphase == 0 ? b : !b; d.sphase++; return r;
}
static double presence_from = -1, presence_to = -1;
static bool ow_rail() { return SIM.rail; }
static void ow_fall() {
  fall_at = SIM.now_us;
  for (auto& d : dss) { d.hold_until = -1; d.slot_tx = false; if (!d.present || !ow_rail()) continue;
    if (ds_tx_mode(d)) { d.slot_tx = true; int b = ds_next_tx(d); if (b == 0) d.hold_until = SIM.now_us + ds_hold_us; } }
}
static void ow_release() {
  double low = SIM.now_us - fall_at;
  if (low >= 480) {        // reset pulse
    bool any = false;
    if (ow_rail()) for (auto& d : dss) if (d.present) { d.st = DS::ROMCMD; d.bits = 0; d.acc = 0; d.selected = false; any = true; }
    if (any) { presence_from = SIM.now_us + 30; presence_to = SIM.now_us + 150; }
    return;
  }
  if (low > 15 && low < 60) flag("ow_low_time_out_of_spec_us", std::to_string(low));
  int bit = low < 30 ? 1 : 0;
  for (auto& d : dss) if (d.present && ow_rail() && !d.slot_tx) ds_got_bit(d, bit);
}
int gpio_get_level(gpio_num_t p) {
  if (p != PIN_OW) return 1;
  if (!ow_rail()) return 0;                      // ไม่มีไฟเลี้ยง pull-up
  if (m_low) return 0;
  if (SIM.now_us >= presence_from && SIM.now_us < presence_to) return 0;
  for (auto& d : dss) if (d.present && SIM.now_us < d.hold_until) return 0;
  return 1;
}
void gpio_set_level(gpio_num_t p, int v) {
  if (p != PIN_OW || ow_mode != GPIO_MODE_INPUT_OUTPUT_OD) return;
  if (!v && !m_low) { m_low = true; ow_fall(); }
  else if (v && m_low) { m_low = false; ow_release(); }
}
void gpio_reset_pin(gpio_num_t p) { if (p == PIN_OW) { m_low = false; ow_mode = 0; } }
void gpio_set_direction(gpio_num_t p, int m) { if (p == PIN_OW) ow_mode = m; }

// ---------------- pins / rail ----------------
static int en_mode = INPUT, en_level = 1;
static void rail_update() {
  bool on = en_mode == OUTPUT && en_level == 0;
  if (on && !SIM.rail) { SIM.rail = true; SIM.rail_on_at = SIM.now_us; scd.power_on(); sht = SHT40(); bh = BH1750(); for (auto& d : dss) d.power_on(); }
  if (!on && SIM.rail) { SIM.rail = false; for (auto& d : dss) d.st = DS::DEAD; }
}
void pinMode(int pin, int mode) {
  if (pin == PIN_EN) { en_mode = mode; if (mode == OUTPUT) en_level = 0; rail_update(); }
  if (pin == PIN_LED_ && mode == INPUT) SIM.led = false;
  if (pin == PIN_OW && mode == INPUT) { m_low = false; ow_mode = 0; }
}
void digitalWrite(int pin, int v) {
  if (pin == PIN_EN) { en_level = v; rail_update(); }
  if (pin == PIN_LED_) SIM.led = (v == 0);
  if (pin == PIN_LED_ && v == 0) FLAGS["led_on_events"] = std::to_string(FLAGS.count("led_on_events") ? std::stoi(FLAGS["led_on_events"]) + 1 : 1);
}
uint32_t analogReadMilliVolts(int pin) {
  SIM.advance(60);
  if (pin == PIN_BAT_) {
    double vt = SIM.vocv - SIM.total_mA() / 1000.0 * SIM.rint;
    return (uint32_t)std::lround(std::min(3100.0, vt / 2 * 1000 * (1 + SIM.div_err) + noise(6)));
  }
  if (pin == PIN_MO) {
    if (!SIM.rail || !SIM.has_moist) return (uint32_t)std::lround(std::max(0.0, 30 + noise(30)));
    if (SIM.now_us - SIM.rail_on_at < 100e3) { flag("moist_read_before_settle"); return 900; }
    double air = 2450, water = 1150;
    return (uint32_t)std::lround(air - (air - water) * SIM.moist + noise(12));
  }
  return 0;
}

// ---------------- sleep / output ----------------
extern char __start_rtcdata[], __stop_rtcdata[];
static double sleep_timer_us = -1; static int ext1 = 0;
esp_sleep_wakeup_cause_t esp_sleep_get_wakeup_cause() { return SIM.wake == 1 ? ESP_SLEEP_WAKEUP_TIMER : SIM.wake == 2 ? ESP_SLEEP_WAKEUP_EXT1 : ESP_SLEEP_WAKEUP_UNDEFINED; }
static double lsleep_us = 0;
void esp_sleep_enable_timer_wakeup(uint64_t us) { sleep_timer_us = (double)us; lsleep_us = (double)us; }
void esp_sleep_enable_ext1_wakeup(uint64_t mask, int) { ext1 = (mask == (1ULL << 2)); }
int esp_light_sleep_start() {
  if (SIM.wifi_on) flag("light_sleep_with_wifi_on");
  SIM.lsleep = true; SIM.advance(lsleep_us); SIM.lsleep = false; sleep_timer_us = -1; return 0;
}
static std::map<std::string, std::string> PREFS;
static void finish(int code) {
  { std::ofstream f(P("rtc.bin"), std::ios::binary); f.write(__start_rtcdata, __stop_rtcdata - __start_rtcdata); }
  save_kv(P("dev.txt"), DEV);
  { std::ofstream o(P("out.txt"));
    o << "awake_us=" << SIM.now_us << "\nmAs=" << SIM.mAs << "\nsleep_us=" << sleep_timer_us << "\next1=" << ext1
      << "\nbrownout=" << SIM.brownout << "\nvmin=" << SIM.vmin << "\nposts=" << SIM.posts << "\ncode=" << code << "\nntp=" << (SIM.ntp_on ? 1 : 0) << "\n";
    for (auto& [k, v] : FLAGS) o << "flag_" << k << "=" << v << "\n"; }
  { std::ofstream s(P("serial.log"), std::ios::app); s << SIM.serial_out; }
  std::_Exit(0);
}
void esp_deep_sleep_start() {
  if (SIM.rail) flag("deep_sleep_with_rail_on");
  if (SIM.wifi_on) flag("deep_sleep_with_wifi_on");
  if (SIM.led) flag("deep_sleep_with_led_on");
  finish(0);
}
void sim_brownout() { SIM.brownout = 1; sleep_timer_us = -1; ext1 = 0; finish(3); }

// ---------------- Preferences ----------------
static std::string K(const std::string& ns, const char* k) { return ns + "." + k; }
static void psave() { save_kv(P("prefs.txt"), PREFS); FLAGS["nvs_writes"] = std::to_string(FLAGS.count("nvs_writes") ? std::stoi(FLAGS["nvs_writes"]) + 1 : 1); }
String Preferences::getString(const char* k, const char* d) { auto it = PREFS.find(K(ns, k)); return it == PREFS.end() ? String(d) : String(it->second); }
int Preferences::getInt(const char* k, int d) { auto it = PREFS.find(K(ns, k)); return it == PREFS.end() ? d : std::stoi(it->second); }
float Preferences::getFloat(const char* k, float d) { auto it = PREFS.find(K(ns, k)); return it == PREFS.end() ? d : std::stof(it->second); }
uint16_t Preferences::getUShort(const char* k, uint16_t d) { auto it = PREFS.find(K(ns, k)); return it == PREFS.end() ? d : (uint16_t)std::stoi(it->second); }
bool Preferences::getBool(const char* k, bool d) { auto it = PREFS.find(K(ns, k)); return it == PREFS.end() ? d : it->second == "1"; }
void Preferences::putString(const char* k, const String& v) { if (ro) flag("pref_write_readonly"); PREFS[K(ns, k)] = v.s; psave(); }
void Preferences::putInt(const char* k, int v) { if (ro) flag("pref_write_readonly"); PREFS[K(ns, k)] = std::to_string(v); psave(); }
void Preferences::putFloat(const char* k, float v) { if (ro) flag("pref_write_readonly"); char b[32]; snprintf(b, 32, "%.6g", v); PREFS[K(ns, k)] = b; psave(); }
void Preferences::putUShort(const char* k, uint16_t v) { if (ro) flag("pref_write_readonly"); PREFS[K(ns, k)] = std::to_string(v); psave(); }
uint32_t Preferences::getUInt(const char* k, uint32_t d) { auto it = PREFS.find(K(ns, k)); return it == PREFS.end() ? d : (uint32_t)std::stoul(it->second); }
void Preferences::putUInt(const char* k, uint32_t v) { if (ro) flag("pref_write_readonly"); PREFS[K(ns, k)] = std::to_string(v); psave(); }
void Preferences::putBool(const char* k, bool v) { if (ro) flag("pref_write_readonly"); PREFS[K(ns, k)] = v ? "1" : "0"; psave(); }

// ---------------- HTTP ----------------
int HTTPClient::POST(const String& body) {
  if (WiFi.status() != WL_CONNECTED) return -1;
  auto rec = [&](const char* note) {
    std::ofstream f(P("posts.jsonl"), std::ios::app);
    f << "{\"t_us\":" << (long long)(SIM.t0_us + SIM.now_us) << ",\"note\":\"" << note << "\",\"body\":" << body.s << "}\n"; SIM.posts++; };
  switch (SIM.http_mode) {
    case 0: SIM.advance(SIM.http_s * 1e6); rec("ok"); resp = "ok"; return 200;   // HTTPC_FORCE_FOLLOW_REDIRECTS: ESP32 ตามเด้งแล้วได้ 200 สุดท้าย
    case 1: SIM.advance(SIM.http_s * 1e6); rec("ok"); resp = "ok"; return 200;
    case 2: SIM.advance(8e6); return -11;
    case 3: SIM.advance(SIM.http_s * 1e6); resp = ""; return 500;
    case 4: SIM.advance(8e6); rec("lost_response"); return -11;
  }
  return -1;
}

// ---------------- main: 1 บูต ----------------
void setup();
int main(int argc, char** argv) {
  SIM.dir = argc > 1 ? argv[1] : ".";
  auto in = kv(P("in.txt"));
  auto g = [&](const char* k, double d) { return in.count(k) ? std::stod(in[k]) : d; };
  SIM.t0_us = g("t0_us", 0); SIM.epoch_ok = g("epoch_ok", 0) != 0; SIM.wake = (int)g("wake", 0); SIM.vocv = g("vocv", 3.9); SIM.rint = g("rint", 0.08);
  SIM.airT = g("airT", 25); SIM.rh = g("rh", 85); SIM.matT = g("matT", 25); SIM.matT2 = g("matT2", 24); SIM.moist = g("moist", 0.5);
  SIM.lux = g("lux", 3); SIM.co2 = g("co2", 600);
  SIM.has_sht = g("has_sht", 1); SIM.has_ds = g("has_ds", 1); SIM.has_ds2 = g("has_ds2", 0); SIM.has_moist = g("has_moist", 1);
  SIM.has_scd = g("has_scd", 0); SIM.has_bh = g("has_bh", 0);
  SIM.wifi_ok = g("wifi_ok", 1); SIM.wifi_s = g("wifi_s", 2.5); SIM.wifi_fast_s = g("wifi_fast_s", 0.9); SIM.http_mode = (int)g("http_mode", 0); SIM.http_s = g("http_s", 3.5);
  SIM.div_err = g("div_err", 0); ds_hold_us = g("ds_hold_us", 25);
  rng.seed((unsigned)g("seed", 1));
  { std::ifstream f(P("serial.txt")); std::string l; while (std::getline(f, l)) { auto p = l.find(' '); if (p != std::string::npos) SIM.serial_in.push_back({std::stod(l.substr(0, p)), l.substr(p + 1)}); } }
  PREFS = kv(P("prefs.txt")); DEV = kv(P("dev.txt"));
  if (SIM.wake != 0) { std::ifstream f(P("rtc.bin"), std::ios::binary); f.read(__start_rtcdata, __stop_rtcdata - __start_rtcdata); }
  if (SIM.has_sht) Wire.devs[0x44] = &sht;
  if (SIM.has_scd) Wire.devs[0x62] = &scd;
  if (SIM.has_bh) Wire.devs[0x23] = &bh;
  static double tA, tB; tA = SIM.matT; tB = SIM.matT2;
  if (SIM.has_ds) { DS d; uint8_t r[8] = {0x28, 0xA1, 0xB2, 0xC3, 0xD4, 0x01, 0x00, 0}; r[7] = crc_m(r, 7); memcpy(d.rom, r, 8); d.T = &tA; dss.push_back(d); }
  if (SIM.has_ds2) { DS d; uint8_t r[8] = {0x28, 0x77, 0x66, 0x55, 0x44, 0x02, 0x00, 0}; r[7] = crc_m(r, 7); memcpy(d.rom, r, 8); d.T = &tB; dss.push_back(d); }
  setup();
  flag("setup_returned_without_sleep");
  finish(2);
}
