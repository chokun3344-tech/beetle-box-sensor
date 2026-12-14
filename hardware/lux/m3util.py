# เครื่องมือ CAD (manifold3d) ใช้ร่วม: รูปทรงพื้นฐาน + บันทึก STL
import numpy as np, struct
from manifold3d import Manifold, CrossSection, JoinType
SEG = 96
def rr(w, h, r, seg=SEG):
    r = min(r, w / 2 - 1e-3, h / 2 - 1e-3)
    return CrossSection.square((w - 2 * r, h - 2 * r), center=True).offset(r, JoinType.Round, 2.0, seg)
def slab(cs, z0, z1):
    return cs.extrude(z1 - z0).translate((0, 0, z0))
def hull(*ms):
    return Manifold.batch_hull(list(ms))
def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))
def cylz(cx, cy, r, z0, z1, seg=64):
    return Manifold.cylinder(z1 - z0, r, r, seg).translate((cx, cy, z0))
def cylx(cy, cz, r, x0, x1, seg=64):
    return Manifold.cylinder(x1 - x0, r, r, seg).rotate((0, 90, 0)).translate((x0, cy, cz))
def cyly(cx, cz, r, y0, y1, seg=64):
    return Manifold.cylinder(y1 - y0, r, r, seg).rotate((-90, 0, 0)).translate((cx, y0, cz))
def union(ms):
    ms = [m for m in ms if m is not None]
    return Manifold.batch_boolean(ms, __import__("manifold3d").OpType.Add) if len(ms) > 1 else ms[0]
def round_cs(cs, r, seg=48):
    """ลบมุมนูน+เว้าของ 2D ด้วยรัศมี r"""
    return cs.offset(-r, JoinType.Round, 2.0, seg).offset(2 * r, JoinType.Round, 2.0, seg).offset(-r, JoinType.Round, 2.0, seg)
def revolve(pts, seg=SEG):
    """pts = [(r, z)] รอบแกน Z"""
    return CrossSection([pts]).revolve(seg)
def save_stl(m, path):
    mesh = m.to_mesh(); v = np.asarray(mesh.vert_properties)[:, :3]; t = np.asarray(mesh.tri_verts)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    n = np.cross(b - a, c - a); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(t), dtype=[("n", "<f4", 3), ("a", "<f4", 3), ("b", "<f4", 3), ("c", "<f4", 3), ("x", "<u2")])
    rec["n"], rec["a"], rec["b"], rec["c"] = n, a, b, c
    with open(path, "wb") as f:
        f.write(b"\0" * 80); f.write(struct.pack("<I", len(t))); f.write(rec.tobytes())
    return len(t)
def info(m):
    bb = m.bounding_box(); return dict(vol_cm3=round(m.volume() / 1000, 2), bbox=[round(x, 2) for x in bb], genus=m.genus(), status=str(m.status()))
