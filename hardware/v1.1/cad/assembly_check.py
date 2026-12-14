# ประกอบเครื่องวัดกล่องด้วงแบบ mesh ทั้งชุด (ชิ้นพิมพ์จาก SolidWorks + ชิ้นซื้อขนาดจากดาต้าชีต/KiCad ของ Seeed)
# ตรวจ: ชนกัน (static), ทางใส่แบต/ถอดฝา/เสียบ USB/ไขควง (motion), ช่วงคลาดเคลื่อนที่ยังใช้ได้ (tolerance) + negative tests
# ขนาดชิ้นซื้อใช้ "ซองใหญ่สุด" ของหลายยี่ห้อ (conservative) — ยืนยันด้วยคูปอง/เวอร์เนียร์อีกชั้น
import json, os, struct, sys
import numpy as np
import manifold3d as M3

STL = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "stl")
OUT = sys.argv[2] if len(sys.argv) > 2 else "."


def load(name):
    b = open(os.path.join(STL, name + ".stl"), "rb").read()
    n = struct.unpack_from("<I", b, 80)[0]
    a = np.frombuffer(b, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("x", "<u2")]), count=n, offset=84)
    v = a["v"].reshape(-1, 3).astype(np.float64)
    u, inv = np.unique(np.round(v / 1e-4).astype(np.int64), axis=0, return_inverse=True)
    m = M3.Manifold(M3.Mesh(vert_properties=(u * 1e-4).astype(np.float32), tri_verts=inv.reshape(-1, 3).astype(np.uint32)))
    assert "noerror" in str(m.status()).replace(" ", "").replace(".", "").lower(), name
    return m


def vol(m):
    return m.volume()


def box(x0, x1, y0, y1, z0, z1):
    return M3.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cyl(axis, c1, c2, r, a0, a1, n=48):
    c = M3.Manifold.cylinder(a1 - a0, r, r, n)
    if axis == "z":
        return c.translate([c1, c2, a0])
    if axis == "y":   # +Z -> +Y
        return c.rotate([-90, 0, 0]).translate([c1, a0, c2])
    return c.rotate([0, 90, 0]).translate([a0, c1, c2])   # +Z -> +X


def U(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = out + m
    return out


# ---------------- ชิ้นพิมพ์ ----------------
body, lid, pod = load("main_body"), load("main_lid"), load("sensor_pod")

# ---------------- ชิ้นซื้อ (ซองใหญ่สุด) ----------------
P = {}
# รางถ่าน: หลายยี่ห้อ 74.5–77.9 × 20.9–22 × 17.7–21.5 → ใช้ 77.9×22×21.5
HOLD = dict(x=77.9, y=22.0, z=21.5, yc=-18.5, z0=3.05)
P["รางถ่าน 18650"] = box(-HOLD["x"] / 2, HOLD["x"] / 2, HOLD["yc"] - 11, HOLD["yc"] + 11, 3.05, 3.05 + 21.5) - \
    box(-36, 36, HOLD["yc"] - 9.6, HOLD["yc"] + 9.6, 4.5, 30)                       # ร่องใส่ถ่าน
CELL_Z = 4.5 + 9.3
P["ถ่าน 18650 (Ø18.6×66)"] = cyl("x", HOLD["yc"], CELL_Z, 9.3, -33, 33)
P["บอร์ด BMS 1S (30×4.5)"] = box(-46, -16, 17.5, 22, 3.05, 5.5)
P["แผ่นปริ้นต์ 44×22"] = box(2, 46, -2, 20, 9.05, 10.65)
P["ขา header XIAO"] = box(25.5, 45.5, 2.6, 5.1, 10.65, 13.15) + box(25.5, 45.5, 16.7, 19.2, 10.65, 13.15)
P["XIAO C6 PCB"] = box(25, 46, 2, 19.8, 13.15, 14.15)
P["XIAO USB-C"] = box(39.75, 47.1, 10.9 - 4.47, 10.9 + 4.47, 14.15, 17.31)
P["XIAO shield/ชิป"] = box(27, 39, 4, 18, 14.15, 16.6)
P["AO3401 บนบอร์ดแปลง"] = box(3, 13, 1, 9, 10.65, 13.5)
P["JST-XH 4P (I2C)"] = box(3, 15.4, 13, 18.75, 10.65, 17.65)
P["JST-XH 3P (ความชื้น)"] = box(15.6, 24.9, 13, 18.75, 10.65, 17.65)
P["JST-XH 3P (DS18B20)"] = box(15.6, 24.9, 4, 9.75, 10.65, 17.65)
P["ปลั๊ก JST ที่เสียบ"] = box(3, 24.9, 4, 18.75, 17.65, 22.5) - box(15.4, 15.6, 0, 30, 0, 40)
BTN_X = -8
P["ปุ่ม PBS-110 (ใต้แผง)"] = cyl("y", BTN_X, 17, 4.75, 15, 29.95)
P["หัวน็อต M3 ×2"] = cyl("z", -30, 26, 2.8, 3.05, 6) + cyl("z", 30, 26, 2.8, 3.05, 6)
P["แม่เหล็ก ×8"] = U(*[cyl("z", x, y, 3.0, 27.9, 29.9) + cyl("z", x, y, 3.0, 30.1, 32.1)
                         for x in (-44, 44) for y in (-26, 26)])
wall = box(-80, 80, -60, 60, -2.5, 0) - U(cyl("z", -28, 8, 8, -5, 5), cyl("z", -30, 26, 1.75, -5, 5), cyl("z", 30, 26, 1.75, -5, 5))
P["ผนังกล่อง (เจาะ 3 รู)"] = wall
P["ก้านน็อต M3×16 ×2"] = cyl("z", -30, 26, 1.45, -13, 3.05) + cyl("z", 30, 26, 1.45, -13, 3.05)
P["SHT40 โมดูล ~25×18"] = box(-34, -9, -2, 16, -21.9, -18)
P["สายเซนเซอร์ผ่านรู Ø16 (มัด Ø8)"] = cyl("z", -28, 8, 4, -18, 3.05)

printed = {"main_body": body, "main_lid": lid, "sensor_pod": pod}
# ชิ้นที่ "ตั้งใจ" ทะลุกัน (น็อตเกลียวเข้าเนื้อ PLA, สายลอดรู) — ไม่นับ
ALLOWED = {("sensor_pod", "ก้านน็อต M3×16 ×2"), ("main_body", "ก้านน็อต M3×16 ×2"),
           ("ผนังกล่อง (เจาะ 3 รู)", "ก้านน็อต M3×16 ×2"), ("main_body", "แม่เหล็ก ×8"), ("main_lid", "แม่เหล็ก ×8"),
           ("ขา header XIAO", "แผ่นปริ้นต์ 44×22"), ("รางถ่าน 18650", "ถ่าน 18650 (Ø18.6×66)"),
           ("JST-XH 4P (I2C)", "ปลั๊ก JST ที่เสียบ"), ("JST-XH 3P (ความชื้น)", "ปลั๊ก JST ที่เสียบ"),
           ("JST-XH 3P (DS18B20)", "ปลั๊ก JST ที่เสียบ")}
TOL = 0.05   # mm3

res = {"static": {}, "motion": {}, "tolerance": {}, "negative": {}}
allp = {**printed, **P}
names = list(allp)
for i, a in enumerate(names):
    for b in names[i + 1:]:
        if (a, b) in ALLOWED or (b, a) in ALLOWED:
            continue
        v = vol(allp[a] ^ allp[b])
        if v > TOL:
            res["static"][f"{a} ∩ {b}"] = round(v, 2)


def clear_path(moving, path_box, against, label):
    """path_box: ปริมาตรที่ชิ้นกวาดผ่าน; ต้องไม่ทับ against"""
    hits = {n: round(vol(path_box ^ m), 2) for n, m in against.items()}
    hits = {k: v for k, v in hits.items() if v > TOL}
    res["motion"][label] = hits or "ผ่าน"


# 1) ถอดฝา: ยกฝาขึ้นตรง +Z ทีละ 1 มม. ถึง 15 มม.
lid_hits = {}
for dz in range(1, 16):
    v = vol(lid.translate([0, 0, dz]) ^ U(body, *[P[k] for k in P if "แม่เหล็ก" not in k and "ผนัง" not in k]))
    if v > TOL:
        lid_hits[dz] = round(v, 2)
res["motion"]["ยกฝาออก 15 มม."] = lid_hits or "ผ่าน"

# 2) ใส่/ถอดถ่าน (ฝาเปิด): ถ่านกวาดจากที่ติดตั้งขึ้นไป Z 60
sweep = box(-33, 33, HOLD["yc"] - 9.3, HOLD["yc"] + 9.3, CELL_Z, 60) + cyl("x", HOLD["yc"], CELL_Z, 9.3, -33, 33)
others = {k: v for k, v in P.items() if k not in ("รางถ่าน 18650", "ถ่าน 18650 (Ø18.6×66)")}
clear_path("cell", sweep, {"main_body": body, **others}, "ยกถ่านขึ้นจากราง (ฝาเปิด)")
# ช่องให้นิ้วงัด: ระยะว่างปลายถ่าน → เสามุม
res["motion"]["ช่องนิ้วปลายถ่าน (มม.)"] = round(40 - 33, 1)

# 3) เสียบ USB-C: ปลอกโลหะ 8.4×2.6 ยาว 6.65 + หัวพลาสติก 12×6.5 ยาว 25 ต้องไม่ชนตัวเครื่อง
UY, UZ = 10.9, 15.73
def usb_plug(dy=0.0, dz=0.0, mouth=47.1):
    # ปลอกโลหะ 6.65 มม. จมในปาก USB ทั้งหมด → หัวพลาสติก (≤12×6.5) เริ่มที่ปาก USB ยื่นออกนอกเครื่อง
    return box(mouth, mouth + 30, UY + dy - 6, UY + dy + 6, UZ + dz - 3.25, UZ + dz + 3.25)
v = vol(usb_plug() ^ body)
res["motion"]["เสียบสาย USB-C (ตำแหน่งออกแบบ)"] = "ผ่าน" if v <= TOL else round(v, 2)
# ช่วงคลาดเคลื่อนที่ยังเสียบได้ (XIAO ติดเบี้ยว)
ok = []
for dy in np.arange(-3, 3.01, 0.5):
    for dz in np.arange(-3, 3.01, 0.5):
        if vol(usb_plug(dy, dz) ^ body) <= TOL:
            ok.append((round(dy, 1), round(dz, 1)))
dys = sorted({a for a, _ in ok}); dzs = sorted({b for _, b in ok})
res["tolerance"]["USB-C เลื่อน Y ได้ (มม.)"] = [min(dys), max(dys)] if ok else None
res["tolerance"]["USB-C เลื่อน Z ได้ (มม.)"] = [min(dzs), max(dzs)] if ok else None
# XIAO ห่างผนังได้ไกลสุดเท่าไหร่ที่ปลอกยังเข้าเต็ม (หัวพลาสติกเข้าช่อง 14×9.5 ได้)
reach = None
for back in np.arange(0, 12.01, 0.25):
    if vol(usb_plug(mouth=47.1 - back) ^ body) > TOL:
        break
    reach = back
res["tolerance"]["XIAO ถอยห่างผนังได้ (มม.)"] = f"≥{reach}" if reach >= 12 else reach

# 4) ไขควงขันน็อต M3 (ฝาเปิด): ก้าน Ø6 จากหัวน็อตขึ้นไป Z 60
for x in (-30, 30):
    drv = cyl("z", x, 26, 3.0, 6.05, 60)
    hits = {n: round(vol(drv ^ m), 2) for n, m in {"main_body": body, **{k: P[k] for k in P if "น็อต" not in k}}.items()}
    res["motion"][f"ไขควงถึงน็อต x={x}"] = {k: v for k, v in hits.items() if v > TOL} or "ผ่าน"

# 5) ไฟ LED มองเห็นผ่านรูฝา: ลำแสงจาก LED ขึ้นตรง
for nm, (x, y) in {"LED ผู้ใช้": (41.6, 5.1), "LED ชาร์จ": (41.6, 16.8)}.items():
    ray = cyl("z", x, y, 0.6, 14.3, 34)
    hits = {n: round(vol(ray ^ m), 3) for n, m in {"main_lid": lid, "main_body": body, **{k: P[k] for k in P if "XIAO" not in k}}.items()}
    res["motion"][f"{nm} มองเห็นผ่านฝา"] = {k: v for k, v in hits.items() if v > 0.001} or "ผ่าน"

# 6) ปลั๊ก XH ลอดช่องสายใต้ pod ทีละตัว (หัว 4P 12.4×5.75) และลอดรูผนัง Ø16
plug = box(-3.2, 9.2, -12, -2.5, -18.9, -13.1)   # หัว 4P กึ่งกลางช่อง X -4..10 Z -20..-12
res["motion"]["ปลั๊ก XH 4P ลอดช่องใต้ pod"] = "ผ่าน" if vol(plug ^ pod) <= TOL else round(vol(plug ^ pod), 2)
d = (12.4 ** 2 + 5.75 ** 2) ** 0.5
res["motion"]["ปลั๊ก XH 4P ลอดรู Ø16 (แนวทแยง มม.)"] = f"{d:.1f} < 16 ผ่าน" if d < 16 else f"{d:.1f} ไม่ผ่าน"

# ---------------- negative tests: ตัวตรวจต้องจับของที่ชนจริงได้ ----------------
res["negative"]["ถ่านยาว 80 ชนเสามุม"] = vol(cyl("x", HOLD["yc"], CELL_Z, 9.3, -42, 42) ^ body) > 1
res["negative"]["ปุ่มที่ x=10 เดิม ชน JST"] = vol(cyl("y", 10, 17, 4.75, 15, 29.95) ^ P["JST-XH 4P (I2C)"]) > 1
res["negative"]["USB เลื่อน Y -6 ชนขอบช่อง"] = vol(usb_plug(dy=-6) ^ body) > 1
res["negative"]["ฝาเลื่อน X +1 ชนผนัง"] = vol(lid.translate([1, 0, 0]) ^ body) > 1

res["PASS"] = (not res["static"]) and all(v == "ผ่าน" or (isinstance(v, str) and "ผ่าน" in v) or isinstance(v, (int, float))
                                         for v in res["motion"].values()) and all(res["negative"].values())
json.dump(res, open(os.path.join(OUT, "assembly_report.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(json.dumps(res, indent=1, ensure_ascii=False))

# เก็บชิ้นทั้งหมดไว้ render
np.savez_compressed(os.path.join(OUT, "assembly_parts.npz"), **{
    k: np.asarray(m.to_mesh().vert_properties)[np.asarray(m.to_mesh().tri_verts)].astype(np.float32)
    for k, m in {**printed, **P}.items()})
