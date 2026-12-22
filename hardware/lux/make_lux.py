# เครื่องวัดกล่องด้วง LUX (แคปซูล 18650) — CAD ทุกชิ้นพิมพ์ + ซองของจริง + ตรวจชน/ระยะ
# พิกัด มม.: แกนแคปซูล = X (หน้า USB-C ที่ X=0 → ท้ายฝาเกลียว), Z = ออกจากผนังกล่อง (ด้านปุ่ม), Y = ขึ้นบน (ตอนติดกล่อง)
# ติดตั้ง: แคปซูลนอนในแท่น (cradle) ที่ผนังนอกกล่อง ↔ แม่เหล็กดูดผ่านผนัง ↔ pod ในกล่อง · สายเดินซ่อนผ่านรู Ø6
import json, math, os, sys
import numpy as np
from manifold3d import CrossSection, Manifold
from matplotlib.path import Path as MPath
from m3util import *
import lux_params as LP

R, BORE = LP.R, LP.BORE
P = dict(
    R=R, bore=BORE, face=1.6, nose_r=13.4, nose_bore=10.5, nose_len=3.2,
    zb=-5.08,                                   # ผิวบนแผ่นปริ้นต์ (USB-C อยู่กลางหน้า)
    x_col1=5.63, cols=13, rows=7,               # รูแผ่นปริ้นต์ 13×7 ระยะ 2.54
    xiao_x0=2.7, sled=(3.4, 38.0), bulk=(38.0, 39.6), tab=0.4,
    cell_d=18.6, cell_len=65.5,                 # Vapcell INR18650 (ซองใหญ่สุด)
    spring=2.0, cup_floor=1.6, head_len=9.0, thread=(1.5, 7.0, 0.6),   # pitch, ยาว, ลึก
    sleeve_r=LP.SLEEVE_R, rib_r=9.55,
    btn_x=None, led=(7.1, 5.8), cable=(26.5, 3.0, 2.3),
    cradle=(20.0, 92.0, -22.0), mag=(40.0, 80.0), wall=2.2,
)
P["Xc"] = lambda c: P["x_col1"] + 2.54 * (c - 1)
P["btn_x"] = P["Xc"](11.5)
X_CELL0 = P["bulk"][1] + P["tab"]                      # ขั้ว + ของถ่าน
X_CELL1 = X_CELL0 + P["cell_len"]
X_REAR = X_CELL1 + P["spring"] + P["cup_floor"]        # ท้ายฝา
LB = X_REAR - P["head_len"]                             # ท้ายตัวถัง
P.update(cell=(X_CELL0, X_CELL1), rear=X_REAR, LB=LB)
# กันค่าซ้ำเพี้ยน: lux_params.py (ใช้ร่วมกับ render_lux.py) ต้องตรงกับค่าที่คำนวณที่นี่
assert all(round(a, 6) == round(b, 6) for a, b in [(LP.CELL0, X_CELL0), (LP.CELL1, X_CELL1), (LP.X_REAR, X_REAR), (LP.LB, LB)]), "lux_params ไม่ตรง make_lux"
assert abs(P["Xc"](1) - LP.XC(1)) < 1e-9 and abs(P["Xc"](13) - LP.XC(13)) < 1e-9, "XC ไม่ตรง lux_params"

def ax(m):            # ของหมุนรอบแกน Z → แกน X
    return m.rotate((0, 90, 0))
def rev(pts, seg=160):
    return ax(revolve([(r, z) for r, z in pts], seg))
def arc(cx, cz, r, a0, a1, n=10):
    return [(cx + r * math.cos(math.radians(a)), cz + r * math.sin(math.radians(a))) for a in np.linspace(a0, a1, n)]
def yz(cs, x0, x1):   # 2D (u=Y, v=Z) ยืดตามแกน X
    return cs.extrude(x1 - x0).rotate((90, 0, 90)).translate((x0, 0, 0))
def stadium_yz(wy, hz, x0, x1, cy=0.0, cz=0.0):
    return yz(rr(wy, hz, min(wy, hz) / 2 - 1e-3, 48).translate((cy, cz)), x0, x1)

# ---------------- เกลียว ----------------
def thread(r_min, r_maj, pitch, x0, x1, left=False):
    xr = LB - 12.0                                              # จุดอ้างอิงเฟสเดียวกัน
    full = _thread(r_min, r_maj, pitch, xr, LB + 2.0, left)
    return full ^ box(x0, x1, -20, 20, -20, 20)

def _thread(r_min, r_maj, pitch, x0, x1, left=False):
    n = 180; pts = []
    for i in range(n):
        th = 2 * math.pi * i / n; f = i / n
        tri = 1 - abs(2 * f - 1)                               # 0→1→0 ต่อรอบ
        r = r_min + (r_maj - r_min) * min(1.0, max(0.0, (tri - 0.15) / 0.7))  # ยอด/โคนแบน
        pts.append((r * math.cos(th), r * math.sin(th)))
    L = x1 - x0; turns = L / pitch
    m = CrossSection([pts]).extrude(L, int(turns * 90), turns * 360 * (-1 if left else 1))
    return ax(m).translate((x0, 0, 0))

# ---------------- ชิ้นพิมพ์ ----------------
def body():
    f, nr, nb, nl = P["face"], P["nose_r"], P["nose_bore"], P["nose_len"]
    pts = [(0, 0), (nr - 0.3, 0), (nr, 0.3), (nr, nl), (R - 0.35, nl), (R, nl + 0.35), (R, LB - 0.45), (R - 0.45, LB),
           (BORE, LB), (BORE, nl), (nb, nl), (nb, f), (0, f)]
    m = rev(pts)
    pitch, tl, td = P["thread"]
    m = m - thread(BORE - 0.15, BORE + td, pitch, LB - tl - 0.2, LB + 0.5)            # เกลียวใน
    m = m - stadium_yz(12.8, 7.0, -1, 0.6)                                            # แอ่งรับหัวปลั๊ก USB-C
    m = m - stadium_yz(9.4, 3.8, -1, f + 1)                                            # ช่อง USB-C
    bx = P["btn_x"]
    m = m - cylz(bx, 0, 3.65, 13.6, 17, 64) - cylz(bx, 0, 1.85, 9, 17, 32)              # ปุ่ม
    cx, cy, cr = P["cable"]
    m = m - cylz(cx, cy, cr, -17, -10, 32)                                              # รูสายออกใต้
    m = m - wordmark(0.35)
    return m

FONT_CANDIDATES = [os.environ.get("LUX_FONT", ""), os.path.join(os.path.dirname(os.path.abspath(__file__)), "Loma-Bold.otf"),
                   "/usr/share/fonts/opentype/tlwg/Loma-Bold.otf", "C:/Windows/Fonts/Loma-Bold.otf", "C:/Windows/Fonts/Loma-Bold.ttf"]
def _font():
    for p in FONT_CANDIDATES:
        if p and os.path.exists(p): return p
    raise FileNotFoundError("ไม่พบฟอนต์ Loma-Bold: ตั้ง env LUX_FONT=<path> หรือวาง Loma-Bold.otf ไว้ในโฟลเดอร์ LUX")

def wordmark(depth, h=3.6, x_mid=64.0):
    from matplotlib.textpath import TextPath
    from matplotlib.font_manager import FontProperties
    fp = FontProperties(fname=_font())
    tp = TextPath((0, 0), "ด้วงเด็กวิศวะ", size=10, prop=fp); e = tp.get_extents()
    s = h / (e.y1 - e.y0)
    polys = [[((x - (e.x0 + e.x1) / 2) * s, (y - (e.y0 + e.y1) / 2) * s) for x, y in p] for p in tp.to_polygons()]
    def area(p): return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]))
    fixed = []
    for i, p in enumerate(polys):
        p = p[:-1] if p[0] == p[-1] else p
        depth = sum(MPath(q).contains_point(p[0]) for j, q in enumerate(polys) if j != i)
        want_ccw = depth % 2 == 0
        fixed.append(p if (area(p) > 0) == want_ccw else p[::-1])
    cs = CrossSection(fixed)
    # 2D: u=X (ยาว), v=Y (สูงตัวอักษร = ขึ้นบนตอนติดผนัง) · ตัดลงจากผิวบน (Z+) ลึก depth
    zt = math.sqrt(R * R - (h / 2) ** 2)
    return cs.extrude(6).translate((x_mid, 0, zt - depth))

def bezel():
    nr, nl = P["nose_r"], P["nose_len"]
    pts = [(nr + 0.05, 0.35), (nr + 0.4, 0)] + arc(R - 1.0, 1.0, 1.0, 270, 360) + [(R, nl - 0.3), (R - 0.3, nl), (nr + 0.05, nl)]
    return rev(pts)

def cap():
    pitch, tl, td = P["thread"]
    x0 = LB - tl                                          # หน้าปลั๊ก (ดันปลอกถ่าน)
    rin = P["cell_d"] / 2 + 0.45
    pts = [(rin, x0), (12.0, x0), (12.0, LB), (R - 0.35, LB), (R, LB + 0.35), (R, X_REAR - 1.6)]
    pts += arc(R - 1.6, X_REAR - 1.6, 1.6, 0, 90, 12)[1:]
    pts += [(3.0, X_REAR + 0.3), (0, X_REAR + 0.4), (0, X_CELL1 + P["spring"]), (rin, X_CELL1 + P["spring"])]
    m = rev(pts)
    m = m + thread(11.9, BORE + td - 0.2, pitch, x0 + 0.6, LB - 0.2)
    m = m - cylx(0, 0, rin, x0 - 1, X_CELL1 + P["spring"], 96)
    # ร่องจับ 30 เส้น (แคปซูลยาวกลางหัวฝา)
    cut = []
    for i in range(30):
        a = 2 * math.pi * i / 30; y, z = (R + 0.12) * math.cos(a), (R + 0.12) * math.sin(a)
        s0 = Manifold.sphere(0.55, 24).translate((LB + 2.6, y, z)); s1 = Manifold.sphere(0.55, 24).translate((X_REAR - 2.6, y, z))
        cut.append(hull(s0, s1))
    m = m - union(cut)
    # วงเส้นสลักหน้าท้าย
    m = m - rev([(6.0, X_REAR + 0.1), (6.5, X_REAR + 0.1), (6.5, X_REAR + 1), (6.0, X_REAR + 1)])
    return m

ACT_TOP = P["zb"] + 13.0                      # ยอด actuator tact switch 6×6×13
STEM_BOT = ACT_TOP + 0.25                     # ข้อ 1: เว้นช่อง 0.25 มม. ตอนพัก (เดิม 0.08 → กดติดตั้งผิดเมื่อชิ้นคลาดเคลื่อน)

def button(dr=0.0):                           # dr = ปรับรัศมีหัว ±0.2 สำหรับทดสอบพิมพ์ fit
    bx = P["btn_x"]
    head = cylz(bx, 0, 3.45 + dr, 14.0, 16.5, 64) ^ cylx(0, 0, R + 0.15, bx - 5, bx + 5, 160)
    stem = cylz(bx, 0, 1.6, STEM_BOT, 14.1, 32)
    flange = cylz(bx, 0, 2.6, 11.9, 12.5, 48)
    return union([head, stem, flange])

def sled():
    x0, x1 = P["sled"]; zb = P["zb"]; rs = P["sleeve_r"]
    disk = CrossSection.circle(rs, 128)
    floor = disk ^ CrossSection.square((40, 40)).translate((-20, -40 - 10.8))
    rail = disk ^ union_cs([CrossSection.square((6, 20)).translate((7.9, zb - 1.6 - 20)), CrossSection.square((6, 20)).translate((-13.9, zb - 1.6 - 20))])
    cs = round_cs(floor + rail, 0.4)
    m = yz(cs, x0, x1)
    # ลิ้นกดขอบบอร์ดช่วงท้าย (ไม่มี header)
    lip = disk ^ union_cs([CrossSection.square((6, 0.8)).translate((8.85, zb + 0.05)), CrossSection.square((6, 0.8)).translate((-14.85, zb + 0.05))])
    post = disk ^ union_cs([CrossSection.square((6, 2.7)).translate((9.45, zb - 1.7)), CrossSection.square((6, 2.7)).translate((-15.45, zb - 1.7))])
    m = m + yz(lip + post, 24.5, x1)
    # ผนังกั้น
    b0, b1 = P["bulk"]
    bulk = yz(disk, b0, b1) - cylx(0, 0, 3.0, b0 - 1, b1 + 1, 48)
    bulk = bulk - box(b0 - 1, b1 + 1, -1.6, 1.6, 10.6, 14)                 # ช่องแถบนิกเกิลขั้วลบ
    bulk = bulk - cylx(-4.0, -8.5, 1.4, b0 - 1, b1 + 1, 24)                # รูสาย B+
    m = m + bulk
    cx, cy, cr = P["cable"]
    m = m - cylz(cx, cy, cr, -17, -5, 32)
    return m

def union_cs(l):
    out = l[0]
    for c in l[1:]: out = out + c
    return out

def sleeve():
    x0 = P["bulk"][1]; x1 = LB - P["thread"][1]
    rs, rr_ = P["sleeve_r"], P["rib_r"]
    ring = CrossSection.circle(rs, 128) - CrossSection.circle(rs - 0.9, 128)
    ribs = []
    for a in (90, 210, 330):
        w = 3.6 if a == 90 else 2.4
        rib = CrossSection.square((rs - 0.3 - rr_, w)).translate((rr_, -w / 2)).rotate(a)
        ribs.append(rib)
    cs = ring + union_cs(ribs)
    cs = cs - CrossSection.square((0.6, 2.0)).translate((rr_ - 0.01, -1.0)).rotate(90)      # ร่องแถบนิกเกิล
    m = yz(round_cs(cs, 0.25), x0, x1)
    return m

def cradle():
    x0, x1, zw = P["cradle"]
    so = CrossSection.circle(R + 2.2, 160)
    top_cut = CrossSection.square((60, 60)).translate((-30, 3.0))
    arms = so - top_cut
    foot = CrossSection.square((26, -zw - 9)).translate((-13, zw))
    cs = round_cs((arms + foot) - CrossSection.circle(R + 0.15, 160), 0.8)
    m = yz(cs, x0, x1)
    m = m ^ slab(rr(x1 - x0, 60, 9), -60, 60).translate(((x0 + x1) / 2, 0, 0))
    for mx in P["mag"]:
        m = m - cylz(mx, 0, 3.15, zw - 1, zw + 4.2, 48)                     # แม่เหล็ก 6×2 ซ้อน 2
    cx, cy, cr = P["cable"]
    m = m - cylz(cx, cy, 3.0, zw - 1, -12, 32)                               # ทางสาย Ø6 (ตามแผน)
    m = m - box(x0 + 8, x1 - 8, -1.2, 1.2, -16.4, -15.0)                     # ร่องระบายน้ำ/ฝุ่น
    return m

def pod():
    x0, x1, zw = P["cradle"]; zi = zw - P["wall"]
    L, Wd, T = 62.0, 26.0, 14.0; cx = 53.0
    outer = hull(slab(rr(L, Wd, 9), zi - T + 3, zi).translate((cx, 0, 0)), slab(rr(L - 6, Wd - 6, 6), zi - T, zi - T + 0.01).translate((cx, 0, 0)))
    inner = hull(slab(rr(L - 3.2, Wd - 3.2, 7.4), zi - T + 4.2, zi - 1.6).translate((cx, 0, 0)), slab(rr(L - 9, Wd - 9, 4.5), zi - T + 1.6, zi - T + 1.61).translate((cx, 0, 0)))
    m = outer - inner
    for i in range(9):                                                        # ช่องระบายแนวตั้ง 9 ช่อง หน้า pod
        x = cx - 16 + 4 * i
        m = m - slab(rr(1.6, 12, 0.79), zi - T - 1, zi - T + 2.5).translate((x, 2, 0))
    for mx in P["mag"]:
        m = m + cylz(mx, 0, 4.6, zi - 5.6, zi, 48) - cylz(mx, 0, 3.15, zi - 4.3, zi + 0.1, 48)
    cxx, cy, cr = P["cable"]
    m = m - cylz(cxx, cy, 2.4, zi - 3, zi + 1, 32)
    for yo in (-6.0, 6.0):                                                    # ช่องสายโพรบออกด้านล่าง (−Y)
        m = m - cyly(cx + yo * 2.5, zi - T / 2, 2.6, -Wd, -Wd / 2 + 3, 32)
    return m

# ---------------- ของจริง (ซองขนาด) ----------------
def real_parts():
    zb = P["zb"]; X = P["Xc"]; x0 = P["xiao_x0"]
    pcb_z0 = zb + 2.5
    d = {}
    d["perfboard"] = box(X(1) - 1.57, X(P["cols"]) + 1.57, -9.2, 9.2, zb - 1.6, zb)
    d["under_wiring"] = box(X(1) - 1.0, X(P["cols"]) + 1.0, -7.6, 7.6, zb - 3.4, zb - 1.6)
    d["headers"] = union([box(X(1) - 1.27, X(7) + 1.27, s * 7.62 - 1.25, s * 7.62 + 1.25, zb, pcb_z0) for s in (-1, 1)])
    d["xiao_pcb"] = box(x0, x0 + 21.0, -8.9, 8.9, pcb_z0, pcb_z0 + 1.0)
    d["xiao_shield"] = box(x0 + 7.5, x0 + 19.0, -6.7, 6.7, pcb_z0 + 1.0, pcb_z0 + 3.15)
    d["usb_c"] = box(x0 - 1.1, x0 + 6.25, -4.47, 4.47, pcb_z0 + 1.0, pcb_z0 + 4.16)
    d["switch_6x6x13"] = box(X(11.5) - 3, X(11.5) + 3, -3, 3, zb, zb + 3.5) + cylz(X(11.5), 0, 1.75, zb + 3.5, zb + 13.0, 32)
    d["parts_rear"] = box(X(8) - 1.3, X(13) + 1.3, -6.4, 6.4, zb, zb + 9.5) - box(X(10) - 1.3, X(13) + 1.3, -3.6, 3.6, zb, 30)
    d["parts_rear_edge"] = box(X(8) - 1.3, X(13) + 1.3, -8.6, 8.6, zb, zb + 3.0)
    d["bms"] = box(6.0, 36.0, -6.3, -1.8, -10.8, -8.8)
    d["cell"] = cylx(0, 0, P["cell_d"] / 2, X_CELL0, X_CELL1, 64)
    d["spring"] = cylx(0, 0, 7.5, X_CELL1 + 0.2, X_CELL1 + P["spring"], 32)
    d["cable"] = cylz(P["cable"][0], P["cable"][1], 2.0, -30.0, -10.8, 24)
    # แก้แบบ: ไม่ใช้แท่งอะคริลิค Ø2 แล้ว → รูแสง Ø2.1 เปิดว่าง เติมซิลิโคนใส neutral cure เป็นช่องแสง
    d["magnets"] = union([cylz(mx, 0, 3.0, P["cradle"][2] + 0.1, P["cradle"][2] + 4.1, 32) for mx in P["mag"]] +
                         [cylz(mx, 0, 3.0, P["cradle"][2] - P["wall"] - 4.1, P["cradle"][2] - P["wall"] - 0.1, 32) for mx in P["mag"]])
    d["box_wall"] = box(10, 100, -40, 40, P["cradle"][2] - P["wall"], P["cradle"][2])
    return d

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "stl")
    os.makedirs(out, exist_ok=True)
    parts = dict(lux_body=body(), lux_bezel=bezel(), lux_cap=cap(), lux_button=button(), lux_sled=sled(), lux_sleeve=sleeve(),
                 lux_cradle=cradle(), lux_pod=pod(),
                 lux_button_fit_m01=button(-0.1), lux_button_fit_p01=button(+0.1))   # ข้อ 1: ชุดทดสอบ fit ±0.1 (ช่องเดิม 0.2 → 0.3 / 0.1)
    inlay = wordmark(0.3) ^ cylx(0, 0, R - 0.06, 0, 200, 256)          # ทองเติมร่องตัวอักษร (สีทองแต้ม)
    save_stl(inlay, f"{out}/lux_inlay.stl")
    real = real_parts()
    rep = {"size_mm": f"Ø{2 * R:.0f} × {X_REAR + 0.4:.1f} (รวมขอบท้าย +0.4)", "LB": round(LB, 2), "cell_x": [round(X_CELL0, 2), round(X_CELL1, 2)], "parts": {}, "clash": {}, "notes": []}
    for k, m in parts.items():
        n = save_stl(m, f"{out}/{k}.stl"); rep["parts"][k] = dict(info(m), tris=n)
    for k, m in real.items():
        save_stl(m, f"{out}/real_{k}.stl")
    # ชนกัน: ชิ้นพิมพ์ทุกคู่ + ชิ้นพิมพ์ vs ของจริง (ยกเว้นคู่ที่ตั้งใจสัมผัส)
    allow = {("lux_cradle", "magnets"), ("lux_pod", "magnets"),
             ("lux_body", "usb_c"),
             ("lux_button", "lux_button_fit_m01"), ("lux_button", "lux_button_fit_p01"),
             ("lux_button_fit_m01", "lux_button_fit_p01")}          # ชุดทดสอบ fit = ตัวเลือกแทนกัน
    names = list(parts) + list(real)
    allp = {**parts, **real}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a in real and b in real: continue
            v = (allp[a] ^ allp[b]).volume()
            if v > 1e-3:
                rep["clash"][f"{a} × {b}"] = round(v, 3) if (a, b) not in allow and (b, a) not in allow else f"ok-ตั้งใจ {v:.3f}"
    # ระยะใส่ประกอบ: ปลอก/sled ต้องลอดเกลียวใน (r_min = bore−0.15)
    def maxr(m):
        v = np.asarray(m.to_mesh().vert_properties)[:, :3]; return round(float(np.hypot(v[:, 1], v[:, 2]).max()), 2)
    ins = {k: maxr(parts[k]) for k in ("lux_sled", "lux_sleeve")}
    rep["insert_max_r (ต้อง <= เกลียวในต่ำสุด BORE-0.15 - 0.2)"] = ins
    assert all(v <= BORE - 0.15 - 0.2 + 1e-6 for v in ins.values()), f"ปลอก/sled ลอดเกลียวไม่ได้: {ins}"
    rep["thread_min_wall_mm"] = round(R - (BORE + P["thread"][2]), 2)
    rep["usb_plug_reach_mm"] = round(P["xiao_x0"] - 1.1 - 0.6, 2)
    rep["volume_cm3_capsule_envelope"] = round(math.pi * R * R * X_REAR / 1000, 1)
    with open(f"{out}/lux_check.json", "w", encoding="utf-8") as f: json.dump(rep, f, indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in rep.items() if k != "parts"}, indent=1, ensure_ascii=False))
    for k, v in rep["parts"].items(): print(k, v)
