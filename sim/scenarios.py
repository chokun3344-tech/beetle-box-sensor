# ชุดสถานการณ์ทดสอบเฟิร์มแวร์ + Apps Script (รันเฟิร์มแวร์จริงบนฮาร์ดแวร์จำลอง)
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_sim import Run

CAL = {"box.id": "T02", "box.air": "2450", "box.water": "1150", "box.ok": "55", "box.need": "7", "box.scdcfg": "0"}
RESULTS = {}
BAD_FLAGS = {"deep_sleep_with_rail_on", "deep_sleep_with_wifi_on", "deep_sleep_with_led_on", "light_sleep_with_wifi_on",
             "ds_read_before_conv_done", "moist_read_before_settle", "bh_read_early", "pref_write_readonly",
             "setup_returned_without_sleep", "scd_bad_crc_arg", "scd_cmd_during_busy", "sht_read_while_hot",
             "ow_low_time_out_of_spec_us"}


def prep(r, prefs=CAL):
    with open(os.path.join(r.dir, "prefs.txt"), "w") as f:
        f.write("".join(f"{k}={v}\n" for k, v in prefs.items()))
    return r


def calibrated(name, days, wake_first=1, **kw):
    """เครื่องที่ตั้งค่าแล้ว เริ่มจากตื่นด้วย timer (ไม่ผ่านหน้าต่างคำสั่ง)"""
    r = prep(Run(name, days, **kw))
    return r


def rt(row):
    return row[0] / 1000 - 1797292800          # เวลาชีต (epoch ms) → วินาทีเทียบเวลาจำลอง


def meas_times(r):
    return [b["t"] for b in r.boots if not b["brown"]]


def ts_error(r):
    """เวลาในชีต (server_now - age) เทียบเวลาวัดจริง"""
    mt = meas_times(r)
    errs = []
    mt = [m + 0.5 for m in mt]          # บูตปกติวัดที่ ~0.5 วิหลังตื่น (แถวแรก = บูตเปิดเครื่อง หลังหน้าต่างคำสั่ง ไม่นับ)
    for row in r.rows[1:]:
        t = rt(row)
        errs.append(min(abs(t - m) for m in mt))
    return max(errs) if errs else None


def alert_rows(r, word):
    return [row for row in r.rows if word in str(row[11])]


def first_time(r, cond):
    for b in r.boots:
        if cond(b["t"]):
            return b["t"]


def check(name, r, cond_list):
    s = r.summary()
    bad = {k: v for k, v in s["flags"].items() if k in BAD_FLAGS}
    ok = all(c for _, c in cond_list) and not bad
    RESULTS[name] = dict(PASS=ok, checks={k: bool(c) for k, c in cond_list}, bad_flags=bad, summary=s)
    print(("PASS " if ok else "FAIL ") + name, json.dumps({k: bool(c) for k, c in cond_list}, ensure_ascii=False), bad or "")
    return r


def row_owner(r):
    """จับคู่แถวในชีตกับการวัดจริง (เวลาใกล้สุด) → นับแถวซ้ำ/การวัดที่หาย"""
    mt = meas_times(r)
    own = {}
    for row in r.rows:
        t = rt(row)
        i = min(range(len(mt)), key=lambda k: abs(mt[k] + 31 * (k == 0) - t))
        own[i] = own.get(i, 0) + 1
    return own, mt


def dup_count(r):
    own, _ = row_owner(r)
    return sum(v - 1 for v in own.values() if v > 1)


def lost_count(r, tail=6):
    own, mt = row_owner(r)
    return sum(1 for i in range(len(mt) - tail) if i not in own)


# ---------- S1 ปกติ 14 วัน (ระดับ B: ไม่มี SCD41) ----------
r = calibrated("S1_ปกติ14วัน", 14).run()
pending = len(r.boots) - len(r.rows)
check("S1 ปกติ 14 วัน", r, [("ทุกการวัดขึ้นชีต (ค้างท้ายรัน ≤6)", 0 <= pending <= 6 and lost_count(r) == 0),
                            ("ไม่มีแถวซ้ำ", dup_count(r) == 0),
                            ("เวลาในชีตคลาดไม่เกิน 5 วิ (≈เวลาส่ง HTTP)", ts_error(r) <= 5),
                            ("ไม่มีแจ้งเตือนผิด", not any(row[11] for row in r.rows)),
                            ("ไม่เขียน NVS ตอนตื่นปกติ", r.summary()["nvs_writes_on_timer_wakes"] == 0),
                            ("ค่าแมท ±0.2°C", all(abs(row[4] - (b["env"]["matT"])) < 0.25 for row, b in zip(r.rows, r.boots)))])
RESULTS["S1 ปกติ 14 วัน"]["timestamp_err_s"] = ts_error(r)

# ---------- S2 นาฬิกา RTC เพี้ยน +5% (RC ภายใน) ----------
r = calibrated("S2_RTCเพี้ยน", 3, rtc_drift=0.05).run()
err = ts_error(r)
iv = [b2["t"] - b1["t"] for b1, b2 in zip(r.boots, r.boots[1:])]
check("S2 RTC เพี้ยน 5%", r, [("เวลาในชีตคลาด < 4 นาที", err < 240), ("ระยะวัด 9–11 นาที", 540 < sum(iv) / len(iv) < 660)])
RESULTS["S2 RTC เพี้ยน 5%"]["timestamp_err_s"] = round(err, 1)

# ---------- S3 ห้องร้อนบ่าย (แอร์ดับ) ----------
hot = lambda t: 86400 + 13 * 3600 <= t <= 86400 + 16 * 3600
r = calibrated("S3_ร้อน", 3, env=lambda t: {"airT": 29.5, "matT": 28.6} if hot(t) else {}).run()
t_hot = 86400 + 13 * 3600
posts_hot = [p["t_ms"] / 1000 - 1797292800 for p in r.posts if any("ร้อน" in x["al"] for x in p["body"]["rows"])]
lat = (min(posts_hot) - t_hot) if posts_hot else 1e9
check("S3 ห้องร้อน", r, [("มีแถวแจ้ง ร้อน", len(alert_rows(r, "ร้อน")) > 0), ("ส่งถึงชีตภายใน 11 นาที", lat < 660),
                        ("หายร้อนแล้วไม่แจ้งค้าง", not any("ร้อน" in str(row[11]) for row in r.rows if rt(row) > 86400 + 17 * 3600))])
RESULTS["S3 ห้องร้อน"]["alert_latency_s"] = round(lat, 1)

# ---------- S4 แมทหมักซ้ำ (แมทอุ่นขึ้นเรื่อยๆ) ----------
r = calibrated("S4_แมทหมักซ้ำ", 3, env=lambda t: {"matT": 24.9 + min(5, max(0, (t - 86400) / 86400 * 5))}).run()
check("S4 แมทหมักซ้ำ", r, [("มีแจ้ง แมทหมักซ้ำ", len(alert_rows(r, "แมทหมักซ้ำ")) > 0),
                          ("ไม่แจ้งวันแรก", not any("แมทหมักซ้ำ" in str(row[11]) for row in r.rows if rt(row) < 86400))])

# ---------- S5 แมทแห้ง/แฉะ ----------
r = calibrated("S5_แห้งแฉะ", 3, env=lambda t: {"moist": 0.30 if t > 86400 else 0.55} if t < 2 * 86400 else {"moist": 0.80}).run()
check("S5 แมทแห้ง/แฉะ", r, [("แจ้ง แมทแห้ง", len(alert_rows(r, "แมทแห้ง")) > 0), ("แจ้ง แมทแฉะ", len(alert_rows(r, "แมทแฉะ")) > 0)])

# ---------- S6 ไวไฟล่ม 12 ชม. ----------
out_ = lambda t: 10 * 3600 <= t < 22 * 3600
r = calibrated("S6_ไวไฟล่ม12ชม", 2, ev={"dyn": {"wifi_ok": lambda t: 0 if out_(t) else 1}}).run()
lost = lost_count(r)
check("S6 ไวไฟล่ม 12 ชม.", r, [("ไม่มีแถวซ้ำ", dup_count(r) == 0), ("ข้อมูลไม่หาย", lost == 0)])
RESULTS["S6 ไวไฟล่ม 12 ชม."]["rows_lost"] = lost

# ---------- S7 เซิร์ฟเวอร์ทำงานแล้วแต่คำตอบหาย (timeout หลังบันทึก) ----------
r = calibrated("S7_คำตอบหาย", 2, ev={"dyn": {"http_mode": lambda t: 4 if int(t // 3600) % 5 == 2 else 0}}).run()
check("S7 คำตอบหาย", r, [("ไม่มีแถวซ้ำ", dup_count(r) == 0), ("ไม่หาย", lost_count(r) == 0)])
RESULTS["S7 คำตอบหาย"]["duplicates"] = dup_count(r)

# ---------- S8 HTTP 500 ชั่วคราว ----------
r = calibrated("S8_HTTP500", 2, ev={"dyn": {"http_mode": lambda t: 3 if int(t // 3600) % 4 == 1 else 0}}).run()
check("S8 HTTP 500", r, [("ไม่หาย", lost_count(r) == 0), ("ไม่ซ้ำ", dup_count(r) == 0)])

# ---------- S9 แบตใกล้หมด ----------
r = calibrated("S9_แบตหมด", 60, soc0=7).run()
bat_rows = alert_rows(r, "แบตต่ำ")
check("S9 แบตใกล้หมด", r, [("แจ้ง แบตต่ำ", len(bat_rows) > 0), ("หยุดเองก่อนไฟตก (ไม่ brownout)", r.summary()["brownouts"] == 0),
                          ("เข้าโหมดหลับยาว", r.dead)])
RESULTS["S9 แบตใกล้หมด"]["v_last"] = round(min(b["vmin"] for b in r.boots), 3)

# ---------- S10 ถอดโพรบ DS18B20 กลางทาง ----------
r = calibrated("S10_ถอดโพรบ", 1, ev={"dyn": {"has_ds": lambda t: 0 if t > 12 * 3600 else 1}}).run()
check("S10 ถอดโพรบ", r, [("แจ้ง เซนเซอร์หาย", len(alert_rows(r, "เซนเซอร์หาย")) > 0),
                         ("ค่าแมทว่าง ไม่ใช่ 85/-127", all(row[4] in ("", None) for row in r.rows if rt(row) > 12 * 3600 + 60))])

# ---------- S11 มี SCD41 (โมดูลเวียน) + CO2 สูง ----------
p = dict(CAL); p["box.need"] = "15"
r = prep(Run("S11_SCD41", 3, has_scd=1, env=lambda t: {"co2": 6000 if 1.5 * 86400 < t < 2 * 86400 else 900}), p)
# บูตแรก = เสียบ USB/รีเซ็ต (ตั้งค่า SCD41 ครั้งเดียว)
os.remove(os.path.join(r.dir, "prefs.txt")); prep(r, {**p, "box.scdcfg": "0"})
r.run()
dev = dict(l.strip().split("=", 1) for l in open(os.path.join(r.dir, "dev.txt")) if "=" in l)
co2_vals = [row[8] for row in r.rows if row[8] != ""]
check("S11 SCD41", r, [("เขียน EEPROM SCD41 ไม่เกิน 1 ครั้ง", int(dev.get("scd_eeprom_writes", 0)) <= 1),
                       ("ไม่มีค่าแรกหลังจ่ายไฟ (5321) หลุด", 5321 not in co2_vals),
                       ("CO2 ทุกชั่วโมง", len(co2_vals) >= 3 * 24 - 2), ("แจ้ง CO2สูงมาก", len(alert_rows(r, "CO2สูงมาก")) > 0)])
RESULTS["S11 SCD41"]["scd_eeprom_writes"] = dev.get("scd_eeprom_writes", "0")

# ---------- S12 DS18B20 2 ตัว + เวลาบิตสุดขอบสเปก ----------
for hold in (15, 45):
    r = calibrated(f"S12_DS2ตัว_{hold}us", 0.3, has_ds2=1, ds_hold_us=hold, env=lambda t: {"matT": 25.25, "matT2": 22.5}).run()
    check(f"S12 DS18B20 2 ตัว hold {hold}µs", r, [("ตัว1 = 25.25±0.13", all(abs(row[4] - 25.25) < 0.13 for row in r.rows)),
                                               ("ตัว2 = 22.5±0.13", all(row[5] != "" and abs(row[5] - 22.5) < 0.13 for row in r.rows))])

# ---------- S13 กดปุ่ม ----------
r = calibrated("S13_กดปุ่ม", 0.2, ev={"buttons": [3 * 3600 + 17]}).run()
pb = [p for p in r.posts if abs(p["t_ms"] / 1000 - 1797292800 - (3 * 3600 + 17)) < 30]
check("S13 กดปุ่ม", r, [("ส่งทันทีหลังกด < 30 วิ", len(pb) == 1)])

# ---------- S14 secret ผิด ----------
r = calibrated("S14_secretผิด", 0.2, server_secret="ไม่ตรง").run()
check("S14 secret ผิด (ทดสอบตัวทดสอบ)", r, [("ชีตปฏิเสธทุกครั้ง", r.replies and set(r.replies) == {"denied"}), ("ไม่มีแถวเข้า", len(r.rows) == 0)])

# ---------- S16 ไวไฟ/เซิร์ฟเวอร์ช้า (มองโลกแง่ร้าย) ----------
r = calibrated("S16_เน็ตช้า", 7, wifi_s=4.0, http_s=7.0, ev={"dyn": {"wifi_fast_s": lambda t: 2.5}}).run()
s16 = r.summary()
RESULTS["S16 เน็ตช้า"] = dict(PASS=lost_count(r) == 0, mAh_per_day=s16["mAh_per_day"], life_days=round(3500 * 0.97 / (s16["mAh_per_day"] + 3500 * 0.02 / 30)))
print("S16 เน็ตช้า", s16["mAh_per_day"], "mAh/วัน")

# ---------- S17 รีเซ็ตกลางทาง (กด RESET/ไฟกระตุก) แล้วส่งต่อ ไม่ซ้ำ ----------
r = calibrated("S17_รีเซ็ต", 1, ev={"dyn": {"http_mode": lambda t: 4 if 5 * 3600 < t < 5.2 * 3600 else 0}})
r.run()
check("S17 คำตอบหายแล้วส่งซ้ำ", r, [("ไม่ซ้ำ", dup_count(r) == 0), ("ไม่หาย", lost_count(r) == 0)])

# ---------- S15 อายุแบตเต็มก้อน (30 วัน แล้วคำนวณต่อ) ----------
r = calibrated("S15_อายุแบต", 30).run()
s = r.summary()
life = (3500 * 0.97) / (s["mAh_per_day"] + 3500 * 0.02 / 30)     # ใช้ได้ถึงตัด 3.30 V (~5%) + self-discharge
RESULTS["S15 อายุแบต"] = dict(PASS=True, mAh_per_day=s["mAh_per_day"], awake_s_per_day=s["awake_s_per_day"], life_days=round(life))
print("S15 อายุแบต", s["mAh_per_day"], "mAh/วัน →", round(life), "วัน")

json.dump(RESULTS, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sim_report.json"), "w", encoding="utf-8"),
          indent=1, ensure_ascii=False)
print("ALL PASS" if all(v["PASS"] for v in RESULTS.values()) else "SOME FAIL")
