# ตรวจ STL ด้วยตัวเลข: ปิดสนิท (manifold) + ปริมาตรตรง SolidWorks + ไม่ชนกัน/ไม่ชนของจริง (กล่องแทนชิ้นซื้อ)
import json, os, struct, sys
import numpy as np
import manifold3d as M3
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
rep = json.load(open(os.path.join(HERE, "cad_report.json"), encoding="utf-8"))


def load(name):
    b = open(os.path.join(HERE, "stl", name + ".stl"), "rb").read()
    n = struct.unpack_from("<I", b, 80)[0]
    a = np.frombuffer(b, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("x", "<u2")]), count=n, offset=84)
    v = a["v"].reshape(-1, 3).astype(np.float64)
    q = np.round(v / 1e-4).astype(np.int64)
    u, inv = np.unique(q, axis=0, return_inverse=True)
    mesh = M3.Mesh(vert_properties=(u * 1e-4).astype(np.float32), tri_verts=inv.reshape(-1, 3).astype(np.uint32))
    return M3.Manifold(mesh), n


def vol(m):
    return m.volume() if hasattr(m, "volume") else m.get_volume()


def cube(x0, x1, y0, y1, z0, z1):
    return M3.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cylz(x, y, r, z0, z1):
    return M3.Manifold.cylinder(z1 - z0, r, r, 64).translate([x, y, z0])


def cyly(x, z, r, y0, y1):   # แกน Y
    return M3.Manifold.cylinder(y1 - y0, r, r, 64).rotate([-90, 0, 0]).translate([x, y0, z])


out, bad = {}, 0
parts = {}
for name, info in rep.items():
    if "error" in info:
        out[name] = "ERROR " + info["error"]; bad += 1; continue
    m, n = load(name)
    st = str(m.status())
    v = vol(m) / 1000
    good = st.endswith("NoError") and abs(v - info["vol_cm3"]) / info["vol_cm3"] < 0.01 and info["bodies"] == 1
    bad += not good
    parts[name] = m
    out[name] = f"{'OK ' if good else 'BAD'} tris={n} status={st} vol STL {v:.2f} / SW {info['vol_cm3']:.2f} cm3 bodies={info['bodies']} bbox={info['bbox']}"

# ของจริง (ประมาณจากดาต้าชีต — ยืนยันด้วยคูปอง/เวอร์เนียร์ก่อนพิมพ์จริง)
real = {
    "รางแบต 18650 (77×21×19)": cube(-38.5, 38.5, -29.5, -8.5, 3.05, 22),
    "แผ่นปริ้นต์ 44×22": cube(2, 46, -2, 20, 9.05, 10.6),
    "XIAO C6 (21×17.8)": cube(25, 46, 2, 19.8, 10.6, 15.2),
    "ตัวปุ่ม PBS-110": cyly(10, 17, 4.5, 20.5, 29.9),
    "ผนังกล่องด้วง 2.5": cube(-60, 60, -45, 45, -2.5, 0),
    "หัวน็อต M3 (ใน main_body)": cylz(-30, 26, 2.8, 3.05, 6) .__add__(cylz(30, 26, 2.8, 3.05, 6)),
    "โมดูล SCD41 ~23×23×7": cube(-34, -11, -3.5, 17.5, -21.5, -14.5),
    "โมดูล SHT40 ~13×10": cube(-8, 5, 0, 10, -21.5, -18.5),
}
pairs = [("main_body", "main_lid"), ("main_body", "sensor_pod"), ("main_lid", "sensor_pod")]
inter = {}
for a, b in pairs:
    if a in parts and b in parts:
        inter[f"{a} ∩ {b}"] = round(vol(parts[a] ^ parts[b]), 3)
for rn, rm in real.items():
    for pn in ("main_body", "main_lid", "sensor_pod"):
        if pn in parts:
            v = vol(parts[pn] ^ rm)
            if v > 0.01 or rn.startswith("ผนัง"):
                inter[f"{pn} ∩ {rn}"] = round(v, 3)
# negative test: ต้องจับการชนได้จริง
if "main_body" in parts:
    neg = vol(parts["main_body"] ^ cube(-50, 50, -32, 32, 0, 3))
    inter["(negative test) main_body ∩ แผ่นหลัง ต้อง > 0"] = round(neg, 1)
    bad += neg < 1000
coll = {k: v for k, v in inter.items() if v > 0.01 and not k.startswith("(negative")}
bad += len(coll)
res = {"parts": out, "intersections_mm3": inter, "collisions": coll, "PASS": bad == 0}
json.dump(res, open(os.path.join(HERE, "check_report.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(json.dumps(res, indent=1, ensure_ascii=False))
