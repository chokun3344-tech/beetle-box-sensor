// HAL จำลองสำหรับรันเฟิร์มแวร์ box_sensor บนเครื่อง (ทีละ 1 บูต = 1 process)
// เวลาเสมือน, กระแสไฟ, I2C (SHT40/SCD41/BH1750), 1-Wire ระดับบิต (DS18B20), ADC, WiFi/HTTP, Preferences, deep/light sleep
#pragma once
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <map>
#include <functional>
#include <algorithm>
#include <initializer_list>
using std::max; using std::min; using std::isnan;

// ---------------- String (เท่าที่เฟิร์มแวร์ใช้) ----------------
class String {
 public:
  std::string s;
  String() {}
  String(const char* c) : s(c ? c : "") {}
  String(const std::string& x) : s(x) {}
  String(char c) : s(1, c) {}
  String(int v) : s(std::to_string(v)) {}
  String(unsigned v) : s(std::to_string(v)) {}
  String(long v) : s(std::to_string(v)) {}
  String(unsigned long v) : s(std::to_string(v)) {}
  String(float v, int dec = 2) { char b[64]; snprintf(b, sizeof b, "%.*f", dec, v); s = b; }
  String(double v, int dec = 2) { char b[64]; snprintf(b, sizeof b, "%.*f", dec, v); s = b; }
  const char* c_str() const { return s.c_str(); }
  unsigned length() const { return s.size(); }
  void reserve(unsigned n) { s.reserve(n); }
  void trim() { size_t a = s.find_first_not_of(" \t\r\n"), b = s.find_last_not_of(" \t\r\n");
                s = (a == std::string::npos) ? "" : s.substr(a, b - a + 1); }
  String substring(unsigned a) const { return a >= s.size() ? String("") : String(s.substr(a)); }
  String substring(unsigned a, unsigned b) const { return a >= s.size() ? String("") : String(s.substr(a, b - a)); }
  bool startsWith(const char* p) const { return s.rfind(p, 0) == 0; }
  long toInt() const { return atol(s.c_str()); }
  float toFloat() const { return (float)atof(s.c_str()); }
  bool operator==(const char* o) const { return s == o; }
  bool operator==(const String& o) const { return s == o.s; }
  bool operator!=(const char* o) const { return s != o; }
  String& operator+=(const String& o) { s += o.s; return *this; }
  String& operator+=(const char* o) { s += o; return *this; }
  String& operator+=(char c) { s += c; return *this; }
  String& operator+=(int v) { s += std::to_string(v); return *this; }
  String& operator+=(unsigned v) { s += std::to_string(v); return *this; }
  String& operator+=(long v) { s += std::to_string(v); return *this; }
  String& operator+=(unsigned long v) { s += std::to_string(v); return *this; }
  friend String operator+(const String& a, const String& b) { return String(a.s + b.s); }
  friend String operator+(const String& a, const char* b) { return String(a.s + b); }
  friend String operator+(const char* a, const String& b) { return String(std::string(a) + b.s); }
};

void sim_brownout();
// ---------------- เวลาเสมือน + พลังงาน ----------------
struct Sim {
  // อินพุตจาก driver
  double t0_us = 0;            // เวลาเสมือนตอนเริ่มบูต (ตั้งแต่จ่ายไฟครั้งแรก)
  bool ntp_on = false; bool epoch_ok = false; double ntp_base = 1797292800.0;   // epoch_ok: RTC ยังจำเวลาจริงจากบูตก่อน (ไม่ไฟดับ)   // หลัง NTP: time() = epoch จริง = เวลาเสมือน + ntp_base
  int wake = 0;                // 0 poweron, 1 timer, 2 ext1
  double vocv = 3.9, rint = 0.08;
  double airT = 25, rh = 85, matT = 25, matT2 = NAN, moist = 0.5, lux = 3, co2 = 600;
  bool has_sht = true, has_ds = true, has_ds2 = false, has_moist = true, has_scd = false, has_bh = false;
  bool wifi_ok = true; double wifi_s = 2.5, wifi_fast_s = 0.9; int http_mode = 0;   // 0=302 1=200 2=timeout 3=500 4=ประมวลผลแล้วแต่คำตอบหาย
  double http_s = 3.5;
  double div_err = 0.0;        // ความคลาดเคลื่อนตัวแบ่ง (เช่น +0.02 = 2%)
  std::vector<std::pair<double, std::string>> serial_in;   // (ms ตั้งแต่บูต, บรรทัด)
  std::string dir = ".";
  // สถานะ
  double now_us = 0;           // เวลาในบูตนี้ (us)
  double mAs = 0;              // ประจุที่ใช้ในบูตนี้
  bool rail = false, wifi_on = false, lsleep = false, led = false;
  double rail_on_at = -1e18;
  int brownout = 0; double vmin = 9;
  std::string serial_out;
  int posts = 0;
  // อุปกรณ์กินไฟเพิ่ม (mA) ที่ตั้งโดยโมเดลเซนเซอร์
  double dev_mA = 0;
  double scd_busy_until = -1, ds_busy_until = -1, sht_heat_until = -1;
  double cpu_mA() const { return lsleep ? 0.25 : 22.0; }
  double total_mA() const {
    double m = cpu_mA() + 0.0021 + (wifi_on ? 95.0 : 0) + (led ? 1.5 : 0);
    if (rail) {
      m += (has_moist ? 5.0 : 0) + (has_bh ? 0.12 : 0) + (has_scd ? 0.15 : 0);
      if (now_us < scd_busy_until) m += 18.0;
      if (now_us < ds_busy_until) m += 1.0;
      if (now_us < sht_heat_until) m += 60.0;
    }
    return m;
  }
  void advance(double us) {
    if (us <= 0) return;
    double I = total_mA();
    mAs += I * us / 1e6;   // mA·s
    now_us += us;
    double v = vocv - I / 1000.0 * (rint + 0.20);   // ตก R ภายใน + BMS + FET + buck 100%
    if (v < vmin) vmin = v;
    if (v < 2.75 && !brownout) { brownout = 1; sim_brownout(); }
  }
};
extern Sim SIM;

inline unsigned long millis() { return (unsigned long)(SIM.now_us / 1000.0); }
inline unsigned long micros() { return (unsigned long)SIM.now_us; }
inline void delay(unsigned long ms) { SIM.advance(ms * 1000.0); }
inline void delayMicroseconds(unsigned us) { SIM.advance(us); }
inline void ets_delay_us(uint32_t us) { SIM.advance(us); }
inline void setCpuFrequencyMhz(int) {}
template <class T, class L, class H> T constrain(T x, L lo, H hi) { return x < lo ? lo : (x > hi ? hi : x); }
#define INPUT 0
#define OUTPUT 1
#define LOW 0
#define HIGH 1
void pinMode(int pin, int mode);
void digitalWrite(int pin, int v);
uint32_t analogReadMilliVolts(int pin);

// ---------------- time() ----------------
#include <ctime>
#define time sim_time
inline void configTime(long, int, const char*, const char*) { SIM.ntp_on = SIM.wifi_ok; }   // NTP: ซิงก์ทันทีถ้าเน็ตปกติ
inline time_t sim_time(time_t* t) { time_t v = (time_t)((SIM.t0_us + SIM.now_us) / 1e6 + ((SIM.ntp_on || SIM.epoch_ok) ? SIM.ntp_base : 0)); if (t) *t = v; return v; }

// ---------------- RTC memory ----------------
#define RTC_DATA_ATTR __attribute__((section("rtcdata"), used))

// ---------------- Serial ----------------
struct SerialSim {
  size_t li = 0, ci = 0;
  void begin(int) {}
  void flush() {}
  int available() {
    while (li < SIM.serial_in.size()) {
      if (SIM.serial_in[li].first > SIM.now_us / 1000.0) return 0;
      if (ci <= SIM.serial_in[li].second.size()) return 1;
      li++; ci = 0;
    }
    return 0;
  }
  int read() {
    if (!available()) return -1;
    auto& l = SIM.serial_in[li].second;
    int c = ci < l.size() ? l[ci] : '\n';
    ci++;
    return c;
  }
  void print(const char* s) { SIM.serial_out += s; }
  void print(const String& s) { SIM.serial_out += s.s; }
  void println(const char* s = "") { SIM.serial_out += s; SIM.serial_out += "\n"; }
  void println(const String& s) { SIM.serial_out += s.s; SIM.serial_out += "\n"; }
  int printf(const char* f, ...) __attribute__((format(printf, 2, 3))) {
    char b[1024]; va_list a; va_start(a, f); int n = vsnprintf(b, sizeof b, f, a); va_end(a); SIM.serial_out += b; return n;
  }
};
extern SerialSim Serial;

// ---------------- I2C ----------------
struct I2CDev {
  virtual ~I2CDev() {}
  virtual bool write(const std::vector<uint8_t>& d) = 0;   // false = NACK
  virtual bool read(std::vector<uint8_t>& out, size_t n) = 0;
};
struct TwoWire {
  std::map<uint8_t, I2CDev*> devs;
  bool started = false; uint8_t addr = 0; std::vector<uint8_t> tx, rx; size_t rxi = 0;
  bool begin(int, int) { started = true; return true; }
  void setClock(uint32_t) {}
  void end() { started = false; }
  void beginTransmission(uint8_t a) { addr = a; tx.clear(); }
  size_t write(uint8_t b) { tx.push_back(b); return 1; }
  size_t write(const uint8_t* d, size_t n) { tx.insert(tx.end(), d, d + n); return n; }
  uint8_t endTransmission(bool = true) {
    SIM.advance(90.0 * (tx.size() + 1));
    if (!started || !SIM.rail) return 2;
    auto it = devs.find(addr);
    if (it == devs.end()) return 2;
    if (tx.empty()) return 0;                 // แค่ถามที่อยู่ = ACK
    return it->second->write(tx) ? 0 : 3;
  }
  size_t requestFrom(uint8_t a, size_t n, bool = true) {
    SIM.advance(90.0 * (n + 1));
    rx.clear(); rxi = 0;
    if (!started || !SIM.rail) return 0;
    auto it = devs.find(a);
    if (it == devs.end()) return 0;
    if (!it->second->read(rx, n)) return 0;
    return rx.size();
  }
  int read() { return rxi < rx.size() ? rx[rxi++] : -1; }
};
extern TwoWire Wire;

// ---------------- GPIO / 1-Wire ----------------
typedef int gpio_num_t;
#define GPIO_MODE_INPUT 1
#define GPIO_MODE_INPUT_OUTPUT_OD 2
void gpio_reset_pin(gpio_num_t);
void gpio_set_direction(gpio_num_t, int);
void gpio_set_level(gpio_num_t, int);
int gpio_get_level(gpio_num_t);
inline void gpio_hold_en(gpio_num_t) {}
inline void gpio_hold_dis(gpio_num_t) {}
typedef int portMUX_TYPE;
#define portMUX_INITIALIZER_UNLOCKED 0
#define portENTER_CRITICAL(x) (void)(x)
#define portEXIT_CRITICAL(x) (void)(x)

// ---------------- sleep ----------------
typedef int esp_sleep_wakeup_cause_t;
#define ESP_SLEEP_WAKEUP_UNDEFINED 0
#define ESP_SLEEP_WAKEUP_EXT1 3
#define ESP_SLEEP_WAKEUP_TIMER 4
#define ESP_EXT1_WAKEUP_ANY_LOW 0
esp_sleep_wakeup_cause_t esp_sleep_get_wakeup_cause();
void esp_sleep_enable_timer_wakeup(uint64_t us);
void esp_sleep_enable_ext1_wakeup(uint64_t mask, int mode);
[[noreturn]] void esp_deep_sleep_start();
int esp_light_sleep_start();

// ---------------- Preferences ----------------
struct Preferences {
  std::string ns; bool ro = true;
  bool begin(const char* n, bool r) { ns = n; ro = r; return true; }
  void end() {}
  String getString(const char* k, const char* d);
  int getInt(const char* k, int d);
  float getFloat(const char* k, float d);
  uint16_t getUShort(const char* k, uint16_t d);
  bool getBool(const char* k, bool d);
  uint32_t getUInt(const char* k, uint32_t d);
  void putUInt(const char* k, uint32_t v);
  void putString(const char* k, const String& v);
  void putInt(const char* k, int v);
  void putFloat(const char* k, float v);
  void putUShort(const char* k, uint16_t v);
  void putBool(const char* k, bool v);
};

// ---------------- WiFi / HTTP ----------------
#define WL_CONNECTED 3
#define WIFI_STA 1
#define WIFI_OFF 0
struct WiFiSim {
  double done_at = -1; bool up = false; uint8_t bssid[6] = {1, 2, 3, 4, 5, 6}; int fast = 0;
  void mode(int m) { if (m == WIFI_OFF) { SIM.wifi_on = false; up = false; } }
  void begin(const char*, const char*, int ch = 0, const uint8_t* b = nullptr) {
    SIM.wifi_on = true; fast = (ch != 0 && b);
    done_at = SIM.wifi_ok ? SIM.now_us + 1e6 * (fast ? SIM.wifi_fast_s : SIM.wifi_s) : 1e30;
  }
  int status() { up = SIM.wifi_on && SIM.now_us >= done_at; return up ? WL_CONNECTED : 6; }
  void disconnect(bool) { up = false; }
  int channel() { return 6; }
  uint8_t* BSSID() { return bssid; }
  int8_t RSSI() { return -67; }
};
extern WiFiSim WiFi;
struct WiFiClientSecure { void setCACert(const char*) {} int lastError(char* b, size_t n) { if (n) b[0] = 0; return 0; } };   // ซิมไม่จำลอง TLS
#define HTTPC_STRICT_FOLLOW_REDIRECTS 1
#define HTTPC_FORCE_FOLLOW_REDIRECTS 2
struct HTTPClient {
  std::string url, resp;
  String getString() { return String(resp.c_str()); }
  void setFollowRedirects(int) {}
  void setTimeout(int) {}
  bool begin(WiFiClientSecure&, const char* u) { url = u; return true; }
  void addHeader(const char*, const char*) {}
  int POST(const String& body);
  void end() {}
};
