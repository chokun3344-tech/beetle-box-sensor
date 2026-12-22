# CAD กล่อง XL 38×28×20 ซม. (T02) จากรูปสินค้า — ขนาดเดาจากรูป ยกเว้นภายนอกรวม 380×280×200 มม. (ตามป้าย)
# พิกัด มม.: กลางก้นกล่อง = (0,0,0) · X ตามด้านยาว 380 · Y ด้านกว้าง 280 · Z ขึ้น
# ส่วนที่ "เดา" (ยืนยันตอนวัดจริง 20 ธ.ค.) อยู่ใน P ทั้งหมด
import json, os, sys
from m3util import *

P = dict(
    L=380, W=280, H=200,               # ภายนอกรวมฝา (ป้ายสินค้า)
    bot=(352, 252, 24),                # ก้นนอก L,W,R  (ผนังสอบ ~3°/ข้าง ตามรูป)
    top=(370, 270, 30),                # ปากตัวกล่องนอก ที่ z=rim_z
    rim_z=176, wall=2.2, floor=2.6,
    band=(158, 172, 2.0),              # แถบขอบหนาใต้ปาก z0,z1,ยื่น
    flange=(172, 176, 2.2),            # ปีกรองฝา
    lid_skirt=(168, 200), lid_wall=2.4, lid_top=3.0, lid_R=32,
    ridge_w=7, ridge_h=2.5,            # ขอบนูนรอบฝา
    chan=(250, 50, 22, 8),             # ร่องหูหิ้วกลางฝา L,W,R,ลึก
    handle=(176, 26, 6),               # หูหิ้วพับ L,W,หนา
    latch_w=46, latch_h=30, latch_t=4.5,
    latches=[("x", -112, -1), ("x", 112, -1), ("x", -112, 1), ("x", 112, 1), ("y", 0, -1), ("y", 0, 1)],
    mesh=(100, 100, 0, -79),           # หน้าต่างตาข่ายบนฝา (มาตรฐาน XL) w,h,cx,cy — ตำแหน่งเดา
)

def body():
    (bl, bw, br), (tl, tw, tr) = P["bot"], P["top"]
    z1 = P["rim_z"]; t = P["wall"]
    outer = hull(slab(rr(bl - 6, bw - 6, br - 3), 0, 0.01), slab(rr(bl, bw, br), 4, 4.01), slab(rr(tl, tw, tr), z1 - 0.01, z1))
    inner = hull(slab(rr(bl - 2 * t, bw - 2 * t, br - t), P["floor"], P["floor"] + 0.01),
                 slab(rr(tl - 2 * t, tw - 2 * t, tr - t), z1 + 1, z1 + 1.01))
    b0, b1, bo = P["band"]
    band = hull(slab(rr(tl - 3 + 2 * bo, tw - 3 + 2 * bo, tr + bo), b0 + 2, b1),
                slab(rr(tl - 3, tw - 3, tr), b0, b0 + 0.01))
    f0, f1, fo = P["flange"]
    fl = slab(round_cs(rr(tl + 2 * fo, tw + 2 * fo, tr + fo), 0.8), f0, f1)
    # ขอรับตัวล็อค (ปุ่มนูนบนแถบ)
    lugs = []
    # lug เริ่มที่ 1 มม. ใต้ขอบแถบ (ขอบแถบ = (ด้าน−3+2·bo)/2) ให้ต่อกับตัวกล่อง ไม่ลอย
    band_y = (tw - 3 + 2 * bo) / 2; band_x = (tl - 3 + 2 * bo) / 2
    for ax, pos, s in P["latches"]:
        if ax == "x":
            y = s * (band_y - 1.0); lugs.append(box(pos - 16, pos + 16, min(y, y + s * 3.2), max(y, y + s * 3.2), 161, 165))
        else:
            x = s * (band_x - 1.0); lugs.append(box(min(x, x + s * 3.2), max(x, x + s * 3.2), pos - 16, pos + 16, 161, 165))
    m = union([outer, band, fl] + lugs) - inner
    # ซี่เสริมก้น (เหมือนกล่องจริง: วงขอบรองพื้นเว้า 1 มม.)
    m = m - slab(rr(bl - 40, bw - 40, br), -0.1, 1.0)
    # รูสาย Ø6 บนผนังสั้น +X (ทางสายจากแคปซูลไปแท่น) — พิกัดประมาณจาก render_lux.mount_matrix: y≈-29.5, z≈135 ต้องยืนยันตอนติดตั้ง
    m = m - cylx(-29.5, 135.0, 3.0, 178.0, 192.0, 64)
    return m

def lid():
    L, W = P["L"], P["W"]; R = P["lid_R"]; z0, z1 = P["lid_skirt"]; t = P["lid_wall"]
    top_z = z1 - P["ridge_h"]
    outer = hull(slab(rr(L - 2, W - 2, R), z0, z0 + 0.01), slab(rr(L, W, R), z0 + 3, top_z - 1),
                 slab(rr(L - 3, W - 3, R - 1.5), top_z, top_z + 0.01))
    ridge = slab(round_cs(rr(L - 4, W - 4, R - 2) - rr(L - 4 - 2 * P["ridge_w"], W - 4 - 2 * P["ridge_w"], R - 2 - P["ridge_w"]), 1.2), top_z - 0.5, z1)
    inner = slab(rr(L - 2 * t, W - 2 * t, R - t), z0 - 1, top_z - P["lid_top"])
    m = union([outer, ridge]) - inner
    cl, cw, cr, cd = P["chan"]
    m = m - slab(rr(cl, cw, cr), top_z - cd, z1 + 1)
    m = m + (slab(rr(cl + 2 * 2.2, cw + 2 * 2.2, cr + 2.2), top_z - cd - 2.2, top_z - 0.5) - slab(rr(cl, cw, cr), top_z - cd, top_z + 1))
    # หน้าต่างตาข่าย: เปิดช่อง + กรอบนูน 3 มม.
    mw, mh, mx, my = P["mesh"]
    frame = slab(round_cs(rr(mw + 6, mh + 6, 7) - rr(mw, mh, 6), 1.0), top_z, top_z + 1.6).translate((mx, my, 0))
    m = (m + frame) - slab(rr(mw, mh, 6), top_z - 10, top_z + 5).translate((mx, my, 0))
    return m

def handle():
    hl, hw, ht = P["handle"]; cl, cw, cr, cd = P["chan"]
    top_z = P["lid_skirt"][1] - P["ridge_h"]; zb = top_z - cd + 0.4
    bar = slab(round_cs(rr(hl - 40, hw - 6, 8), 1.0), zb + 1.2, zb + ht).translate((0, 0, 0))
    grip = slab(rr(hl - 70, hw - 12, 6), zb + ht - 0.01, zb + ht + 1.2)       # ร่องจับนูนกลาง
    return union([bar, grip])

def handle_caps():
    hl, hw, ht = P["handle"]; cl, cw, cr, cd = P["chan"]
    top_z = P["lid_skirt"][1] - P["ridge_h"]; zb = top_z - cd + 0.4
    out = []
    for s in (-1, 1):
        x = s * (hl / 2 - 14)
        blk = slab(round_cs(rr(34, hw, 5), 1.5), zb, zb + ht + 2.2).translate((x, 0, 0))
        out.append(blk - cyly(x - s * 8, zb + 3.5, 1.6, -hw, hw, 24))
    return union(out)

def latches():
    out = []
    tl, tw = P["top"][0], P["top"][1]; lw, lh, lt = P["latch_w"], P["latch_h"], P["latch_t"]
    zt = P["lid_skirt"][0] + 16      # บานพับบนขอบฝา
    for ax, pos, s in P["latches"]:
        plate = slab(round_cs(rr(lw, lh, 5), 1.2), 0, lt)                     # แผ่นแบน (วางในระนาบ XY ก่อน)
        plate = plate + slab(rr(lw - 14, 6, 3), lt - 0.01, lt + 1.6).translate((0, -lh / 2 + 6, 0))   # สันกดนิ้ว
        plate = plate - slab(rr(lw - 18, 3.2, 1.6), -1, 1.6).translate((0, lh / 2 - 7, 0))           # ร่องเกี่ยว
        for kx in (-lw / 2 + 6, lw / 2 - 6):
            plate = plate + cylx(lh / 2, lt / 2, lt / 2 + 0.8, kx - 5, kx + 5, 32)                    # ข้อบานพับ
        # หมุนให้แผ่นตั้งชิดผนัง
        if ax == "x":
            m = plate.rotate((90, 0, 0)) if s < 0 else plate.rotate((90, 0, 180))
            y = s * (P["W"] / 2 + 0.3)
            m = m.translate((pos, y, zt - lh / 2))
        else:
            m = plate.rotate((90, 0, 90 if s > 0 else -90))
            x = s * (P["L"] / 2 + 0.3)
            m = m.translate((x, pos, zt - lh / 2))
        out.append(m)
    return union(out)

def mesh_panel():
    # ตาข่ายจริง: แผ่น 0.6 มม. เจาะรูช่อง 3.6 มม. เว้นสันละ 1.4 มม. (พื้นที่เปิด ~52%) ในกรอบ 100×100
    mw, mh, mx, my = P["mesh"]; top_z = P["lid_skirt"][1] - P["ridge_h"]
    z0, z1 = top_z - P["lid_top"] - 0.6, top_z - P["lid_top"]
    plate = slab(rr(mw + 6, mh + 6, 7), z0, z1)
    hole, pitch = 3.6, 5.0
    n = int(mw // pitch)
    holes = []
    for i in range(n):
        for j in range(int(mh // pitch)):
            hx = -mw / 2 + pitch / 2 + i * pitch; hy = -mh / 2 + pitch / 2 + j * pitch
            holes.append(box(hx - hole / 2, hx + hole / 2, hy - hole / 2, hy + hole / 2, z0 - 1, z1 + 1))
    m = plate - union(holes)
    return m.translate((mx, my, 0))

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "stl")
    os.makedirs(out, exist_ok=True)
    parts = dict(box_body=body(), box_lid=lid(), box_handle=handle(), box_handle_caps=handle_caps(), box_latches=latches(), box_mesh=mesh_panel())
    rep = {"params": P, "parts": {}, "components": {}}
    for k, m in parts.items():
        n = save_stl(m, f"{out}/{k}.stl"); rep["parts"][k] = dict(info(m), tris=n)
        rep["components"][k] = len(m.decompose())
    # ตัวถัง/ฝา/ตาข่าย/หูหิ้ว ต้องเป็นชิ้นเดียว (ไม่มีชิ้นลอย) — ตัวล็อคแยกชิ้นได้ตามที่ออกแบบ (6 ชิ้น)
    for k in ("box_body", "box_lid", "box_mesh", "box_handle"):
        assert rep["components"][k] == 1, f"{k} มี {rep['components'][k]} ชิ้นแยกกัน (ชิ้นลอย)"
    assert rep["components"]["box_latches"] == len(P["latches"]), "จำนวนตัวล็อคไม่ตรง"
    # ตรวจ: ฝาครอบตัวกล่องโดยไม่ชน, ภายนอกรวม = 380×280×200
    allm = union(list(parts.values()))
    rep["overall_bbox"] = [round(v, 1) for v in allm.bounding_box()]
    rep["lid_body_overlap_cm3"] = round((parts["box_body"] ^ parts["box_lid"]).volume() / 1000, 3)
    rep["latch_body_overlap_cm3"] = round((parts["box_body"] ^ parts["box_latches"]).volume() / 1000, 3)
    rep["inner_volume_L"] = round((hull(slab(rr(352 - 4.4, 252 - 4.4, 22), 2.6, 2.61), slab(rr(370 - 4.4, 270 - 4.4, 28), 176, 176.01))).volume() / 1e6, 1)
    with open(f"{out}/box_check.json", "w", encoding="utf-8") as f: json.dump(rep, f, indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in rep.items() if k != "params"}, indent=1, ensure_ascii=False))
