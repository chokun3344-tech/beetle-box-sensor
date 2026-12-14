# เครื่องวัดกล่องด้วง v1 — สร้างชิ้นงานใน SolidWorks (COM) + export STL
# พิกัดรวม (มม.): ผนังกล่องด้วงอยู่ที่ Z -2.5..0 (นอกกล่อง = Z+), X แนวนอนตามผนัง, Y ขึ้นบน
#   main_body  โมดูลหลักนอกกล่อง (แบต 18650 + XIAO)   Z 0..30
#   main_lid   ฝาหน้าแม่เหล็ก                            Z 27..33
#   sensor_pod โมดูลเซนเซอร์อากาศ/CO2 ในกล่อง            Z -24..-2.5 (ยึดผนังด้วย M3 ×2 ผ่านโมดูลหลัก)
#   probe_clip ตัวหนีบโพรบแมท (capacitive + DS18B20)     พิกัดของตัวเอง
#   fit_coupon คูปองทดสอบสวม (พิมพ์ก่อน)                  พิกัดของตัวเอง
import json, os, sys, time, traceback
sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, r"C:\Users\ratchanon\Mini-bot\cad")
import swlib as S

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "stl"); os.makedirs(OUT, exist_ok=True)
REPORT = {}

# ---------------- ขนาดหลัก ----------------
BX, BY, BZ = 50, 32, 30        # ครึ่งกว้าง X, ครึ่งสูง Y, ลึก Z ของ main_body
WALL, BACK = 2.0, 3.0
R_OUT = 6.0                    # มุมโค้งด้านนอก
MAG_R, MAG_D = 3.15, 2.2       # แม่เหล็ก 6×2 มม.
MAG = [(sx * 44, sy * 26) for sx in (-1, 1) for sy in (-1, 1)]
BOLTS = [(-30, 26), (30, 26)]  # M3 ยึดผ่านผนัง
CABLE = (-28, 8, 8.0)          # รูสายผ่านผนัง Ø16
T_WALL = 2.5                   # ความหนาผนังกล่องด้วงที่เผื่อ (PP ~1.5–2.5)


def ok(f, what):
    if not f:
        raise RuntimeError("feature failed: " + what)
    return f


def body(sw):
    m = S.new_part(sw)
    ok(S.rrect_ax(m, "z", -BX, BX, -BY, BY, 0, BZ, R_OUT), "outer")
    ok(S.box(m, -BX + WALL, BX - WALL, -BY + WALL, BY - WALL, BACK, BZ + 1, cut=True), "cavity")
    # เสามุม (รับแม่เหล็ก) — จมลงพื้น 0.5 กันหน้าสัมผัสพอดี
    ix, iy = BX - WALL, BY - WALL
    ok(S.boxes(m, [(sx * (ix + 0.5), sx * 40, sy * (iy + 0.5), sy * 22) for sx in (-1, 1) for sy in (-1, 1)],
               "z", BACK - 0.5, BZ), "corner posts")
    for x, y in MAG:
        ok(S.cyl(m, "z", x, y, MAG_R, BZ - MAG_D, BZ + 1, cut=True), "magnet pocket")
    # ผนังกั้นช่องแบต / ช่องวงจร + ช่องลอดสาย
    ok(S.box(m, -ix - 0.5, ix + 0.5, -7, -5, BACK - 0.5, 18), "divider")
    ok(S.box(m, 28, 38, -7.5, -4.5, 10, 18.5, cut=True), "divider notch")
    # รางรองแผ่นปริ้นต์ 44×22 (X 2..46, Y -2..20) สูงถึง Z 9
    ok(S.boxes(m, [(2, 46, -2, 0), (2, 46, 18, 20)], "z", BACK - 0.5, 9), "pcb rails")
    # รูทะลุผนังหลัง: สายเซนเซอร์ Ø16, น็อต M3 Ø3.4  (ใช้ตัวนี้เป็นแบบเจาะกล่องได้)
    ok(S.cyl(m, "z", CABLE[0], CABLE[1], CABLE[2], -1, BACK + 1, cut=True), "cable hole")
    for x, y in BOLTS:
        ok(S.cyl(m, "z", x, y, 1.7, -1, BACK + 1, cut=True), "bolt hole")
    # USB-C: XIAO บนขา header (ตัวบอร์ดสูง Z 13.1–14.1, ช่อง USB กลาง Y 10.9 Z 15.7 — ตำแหน่งจาก KiCad ของ Seeed)
    # ช่อง 16×11 ให้หัวพลาสติกสาย (≤12×6.5) เข้าถึงปาก USB ได้แม้ XIAO ติดเบี้ยว ±2 มม.
    ok(S.box(m, BX - WALL - 1, BX + 1, 2.9, 18.9, 10.2, 21.2, cut=True), "usb slot")
    # ปุ่มกด 7 มม. (PBS-110) บนผนังบน — x=-8 (เดิม x=10 ตัวปุ่มชน JST บนแผ่นปริ้นต์ จากเช็คประกอบ)
    ok(S.cyl(m, "y", -8, 17, 3.6, BY - WALL - 1, BY + 1, cut=True), "button hole")
    return m


def lid(sw):
    m = S.new_part(sw)
    ok(S.rrect_ax(m, "z", -BX, BX, -BY, BY, BZ, BZ + 3, R_OUT), "plate")
    c = 0.3; t = 1.5; ix, iy = BX - WALL - c, BY - WALL - c
    lips = [(-36, 36, iy - t, iy), (-36, 36, -iy, -iy + t), (ix - t, ix, -18, 18), (-ix, -ix + t, -18, 18)]
    ok(S.boxes(m, lips, "z", BZ - 3, BZ + 0.5), "lips")
    for x, y in MAG:
        ok(S.cyl(m, "z", x, y, MAG_R, BZ - 1, BZ + MAG_D, cut=True), "magnet pocket")
    # ไฟ LED บน XIAO (จาก KiCad: D4 ผู้ใช้ GPIO15 / CHG1 ไฟชาร์จ) อยู่ห่างขอบ USB 4.4 มม. เยื้องกลาง ±5.8 มม.
    ok(S.cyl(m, "z", 41.6, 5.1, 1.25, BZ - 1, BZ + 4, cut=True), "user led hole")
    ok(S.cyl(m, "z", 41.6, 16.8, 1.25, BZ - 1, BZ + 4, cut=True), "charge led hole")
    try:
        S.fillet_edges(m, [(x, y, BZ + 3) for x, y in ((0, BY), (0, -BY), (BX, 0), (-BX, 0))], 1.2)
    except Exception as e:
        print("lid fillet skipped:", e)
    return m


def pod(sw):
    m = S.new_part(sw)
    z0 = -T_WALL                                   # หน้าแนบผนังด้านใน
    ok(S.rrect_ax(m, "z", -40, 38, -6, 31, z0 - 3, z0, 4), "flange")
    ok(S.rrect_ax(m, "z", -38, 14, -6, 20, -24, z0 - 2.5, 3), "sensor body")
    for x, y in BOLTS:
        ok(S.cyl(m, "z", x, y, 4, z0 - 11, z0 - 2.5), "screw boss")
        ok(S.cyl(m, "z", x, y, 1.3, z0 - 12, z0 + 1, cut=True), "self-tap hole")
    ok(S.box(m, -36, 12, -4, 18, -22, z0 + 1, cut=True), "cavity")
    # ช่องระบาย: พื้นล่าง + หน้า (ติดตาข่ายไนลอนด้านในกันไร/แมลงหวี่)
    xs = [-33, -27, -21, -15, -9]
    ok(S.boxes(m, [(x - 1.25, x + 1.25, -20, -8) for x in xs], "y", -7, -3, cut=True), "bottom vents")
    ok(S.boxes(m, [(x - 1.25, x + 1.25, -2, 12) for x in xs], "z", -25, -21, cut=True), "front vents")
    # ช่องสายโพรบแมทเข้าจากด้านล่าง (ปลั๊ก XH ลอดได้ทีละตัว) อุดกาวร้อนทีหลัง
    ok(S.box(m, -4, 10, -7, -3, -20, -12, cut=True), "probe cable slot")
    return m


def clip(sw):
    m = S.new_part(sw)
    ok(S.box(m, 0, 36, 0, 10, 0, 10), "block")
    ok(S.box(m, -1, 23.6, -1, 11, 4.05, 5.95, cut=True), "pcb slot 1.9")
    ok(S.cyl(m, "y", 30, 5, 3.25, -1, 11, cut=True), "ds18b20 hole 6.5")
    return m


def coupon(sw):
    m = S.new_part(sw)
    ok(S.box(m, 0, 82, 0, 5, 0, 25), "plate")
    ok(S.cyl(m, "y", 7, 12.5, MAG_R, 5 - MAG_D, 6, cut=True), "magnet")
    ok(S.cyl(m, "y", 17, 12.5, 1.3, -1, 6, cut=True), "m3 self-tap")
    ok(S.cyl(m, "y", 25, 12.5, 1.7, -1, 6, cut=True), "m3 clear")
    ok(S.cyl(m, "y", 36, 12.5, 3.6, -1, 6, cut=True), "button 7.2")
    ok(S.cyl(m, "y", 48, 12.5, 3.25, -1, 6, cut=True), "ds18b20 6.5")
    ok(S.box(m, 56, 69, -1, 6, 8.5, 16.5, cut=True), "usb 13x8")
    ok(S.box(m, 73, 74.9, -1, 6, 2, 23, cut=True), "pcb slot 1.9")
    return m


PARTS = {"main_body": body, "main_lid": lid, "sensor_pod": pod, "probe_clip": clip, "fit_coupon": coupon}


def export_stl(sw, m, path):
    S.show(m)
    m.ClearSelection2(True)
    if os.path.exists(path):
        os.remove(path)
    m.Extension.SaveAs3(path, 0, 1, None, None, 0, 0)
    return os.path.exists(path) and os.path.getsize(path) > 200


def main():
    sw = S.app()
    prefs = {211: sw.GetUserPreferenceIntegerValue(211)}
    tog = {t: sw.GetUserPreferenceToggle(t) for t in (69, 70, 71)}
    sw.SetUserPreferenceIntegerValue(211, 0); sw.SetUserPreferenceToggle(71, True)
    sw.SetUserPreferenceToggle(69, True); sw.SetUserPreferenceToggle(70, False)
    only = sys.argv[1:] or list(PARTS)
    try:
        for name in only:
            before = S.open_titles(sw)
            t0 = time.time()
            try:
                m = PARTS[name](sw)
                feats = S.features(m)
                bodies = len(S.cast(m, "IPartDoc").GetBodies2(0, True) or ())
                info = {"bbox": S.bbox(m), "vol_cm3": round(S.volume_cm3(m), 3), "bodies": bodies,
                        "features": len(feats)}
                info["saved"] = S.save(m, os.path.join(HERE, name + ".SLDPRT"))
                info["stl"] = export_stl(sw, m, os.path.join(OUT, name + ".stl"))
                info["s"] = round(time.time() - t0, 1)
                sw.CloseDoc(m.GetTitle())
            except Exception as e:
                info = {"error": repr(e), "trace": traceback.format_exc()[-800:]}
                S.close_new(sw, before)
            REPORT[name] = info
            print(name, info, flush=True)
    finally:
        sw.SetUserPreferenceIntegerValue(211, prefs[211])
        for t, v in tog.items():
            sw.SetUserPreferenceToggle(t, v)
        json.dump(REPORT, open(os.path.join(HERE, "cad_report.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
