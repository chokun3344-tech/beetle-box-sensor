# เรนเดอร์เครื่องวัดกล่องด้วง LUX (แคปซูล ดำด้าน+ทองแชมเปญ) + กล่อง XL T02 จริง — Blender Cycles
# blender -b --factory-startup -P render_lux.py -- <stl_dir> <out_dir> [samples] [res%] [views...]
# พิกัดเครื่อง (มม.): X แกนแคปซูล (หน้า USB X=0), Z ออกจากผนัง (ด้านปุ่ม), Y ขึ้น (ตอนติดกล่อง)
import math, os, sys
import bpy
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
STL = argv[0] if len(argv) > 0 else "stl"
OUT = argv[1] if len(argv) > 1 else "out"
SAMPLES = int(argv[2]) if len(argv) > 2 else 256
RES = int(argv[3]) if len(argv) > 3 else 100
VIEWS = argv[4:] or ["hero", "front", "cutaway", "explode", "box", "boxclose"]
os.makedirs(OUT, exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lux_params as LP          # ค่าพิกัดร่วมกับ make_lux.py (ไม่ hardcode ซ้ำ)
ZB = LP.ZB; XC = LP.XC; X0 = LP.X_XIAO0; PCB0 = ZB + 2.5
LB, XREAR, CELL0, CELL1 = LP.LB, LP.X_REAR, LP.CELL0, LP.CELL1

def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.engine = "CYCLES"
    sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1280; sc.render.resolution_percentage = RES
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
    sc.cycles.max_bounces = 16; sc.cycles.transmission_bounces = 16; sc.cycles.glossy_bounces = 8
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for dev in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = dev; prefs.get_devices()
                if any(d.type == dev for d in prefs.devices):
                    for d in prefs.devices: d.use = d.type == dev
                    sc.cycles.device = "GPU"; print("GPU", dev); break
            except Exception:
                pass
    except Exception as e:
        print("CPU", e)
    MATS.clear()
    return sc

MATS = {}
def mat(name, rgb, rough=0.5, metal=0.0, trans=0.0, emit=None, es=4.0, aniso=0.0, coat=0.0, ior=1.5, alpha=1.0, sheen=0.0):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal; b.inputs["IOR"].default_value = ior
    if trans: b.inputs["Transmission Weight"].default_value = trans
    if aniso: b.inputs["Anisotropic"].default_value = aniso
    if coat: b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = 0.35
    if sheen: b.inputs["Sheen Weight"].default_value = sheen
    if alpha < 1: b.inputs["Alpha"].default_value = alpha
    if emit: b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = es
    if rough >= 0.3 and not metal and not trans and not emit and alpha >= 1: micro(m, rough)   # ผิวด้าน: ร่องเล็กๆ จากการพิมพ์
    MATS[name] = m; return m

def micro(m, rough):
    """Matte print texture: fine noise -> Bump (normal) + roughness jitter. Subtle on purpose."""
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.6; nz.inputs["Detail"].default_value = 8.0; nz.inputs["Roughness"].default_value = 0.65
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.07; bp.inputs["Distance"].default_value = 0.0008
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.0; mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = max(0.05, rough - 0.08); mr.inputs["To Max"].default_value = min(0.95, rough + 0.10)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    nt.links.new(nz.outputs["Fac"], mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])

def materials():
    return dict(
        black=mat("ดำด้าน", srgb("#0a0a0b"), 0.48),
        black2=mat("ดำด้าน 2", srgb("#101011"), 0.55),
        gold=mat("ทองแชมเปญ", srgb("#d6bd8f"), 0.27, 1.0, aniso=0.5),
        goldp=mat("ทองแต้ม", srgb("#cdb27e"), 0.35, 1.0),
        clear=mat("ท่อแสงใส", srgb("#ffffff"), 0.02, trans=1.0, ior=1.49),
        glow=mat("ท่อแสงติด", srgb("#ffd9a8"), 0.05, trans=0.6, emit=srgb("#ffb35c"), es=9.0),
        pcb=mat("PCB ดำ", srgb("#151515"), 0.35), pcbb=mat("PCB น้ำเงิน", srgb("#1d3f8f"), 0.35),
        perf=mat("แผ่นปริ้นต์", srgb("#c8a96a"), 0.6), pin=mat("ขาทอง", srgb("#e2c06a"), 0.25, 1.0),
        steel=mat("สแตนเลส", srgb("#c9ccd1"), 0.2, 1.0), nickel=mat("นิกเกิล", srgb("#b8bbc0"), 0.15, 1.0),
        plast=mat("พลาสติกดำ", srgb("#1b1b1b"), 0.45), cell=mat("ปลอกถ่าน", srgb("#1e6f86"), 0.3),
        res=mat("ตัวต้านทาน", srgb("#5b8fd6"), 0.4), cap=mat("MLCC", srgb("#d8a24a"), 0.4),
        ledo=mat("LED ส้ม", srgb("#ffa000"), 0.2, emit=srgb("#ff9a00"), es=6), ledr=mat("LED แดง", srgb("#6a1010"), 0.3),
        glowr=mat("ท่อแสงแดง", srgb("#ffd0d0"), 0.05, trans=0.6, emit=srgb("#ff3a3a"), es=9.0),
        rub=mat("ยาง", srgb("#0b0b0b"), 0.8), cablem=mat("สายดำ", srgb("#141414"), 0.5),
        wg=mat("สายเขียว", srgb("#2e8b3e"), 0.5),
        wr=mat("สายแดง", srgb("#b51717"), 0.5), wy=mat("สายเหลือง", srgb("#e1b012"), 0.5), wbl=mat("สายฟ้า", srgb("#1b63c6"), 0.5),
        boxc=mat("PP ใส", srgb("#f6f9fb"), 0.04, trans=1.0, ior=1.49), latch=mat("ล็อคขาว", srgb("#f2f0ea"), 0.4),
        mesh=mat("ตาข่าย", srgb("#2a2a2a"), 0.8, alpha=0.55), soil=mat("แมท", srgb("#3b2a1c"), 0.95),
        floor=mat("พื้นมัน", srgb("#0c0c0d"), 0.18, coat=0.4), desk=mat("โต๊ะไม้", srgb("#b9a48a"), 0.55),
    )

def empty(name, parent=None, mm=True):
    o = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(o)
    if parent: o.parent = parent
    elif mm: o.scale = (0.001, 0.001, 0.001)
    return o

def put(o, m, par, off=(0, 0, 0), smooth=True, bevel=0.0):
    o.parent = par; o.location = Vector(o.location) + Vector(off)
    if m is not None: o.data.materials.clear(); o.data.materials.append(m)
    if bevel:
        b = o.modifiers.new("bev", "BEVEL"); b.width = bevel; b.segments = 3; b.limit_method = "ANGLE"
    if smooth and hasattr(o.data, "polygons"):
        for p in o.data.polygons: p.use_smooth = True
    return o

def stl(name, m, par, off=(0, 0, 0), auto=30):
    bpy.ops.wm.stl_import(filepath=os.path.join(STL, name + ".stl"))
    o = bpy.context.selected_objects[0]; o.name = name
    put(o, m, par, off, smooth=False)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.shade_auto_smooth(angle=math.radians(auto))   # ไม่มี try: ถ้า op หาย ต้องให้ล้มทันที (ไม่ใช่ flat เงียบ ๆ)
    return o

def cube(x0, x1, y0, y1, z0, z1, m, par, off=(0, 0, 0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    o = bpy.context.active_object; o.scale = (x1 - x0, y1 - y0, z1 - z0); bpy.ops.object.transform_apply(scale=True)
    return put(o, m, par, off, smooth=False, bevel=bevel)

def cyl(axis, c, r, a0, a1, m, par, off=(0, 0, 0), verts=48):
    rot = {"x": (0, math.pi / 2, 0), "y": (math.pi / 2, 0, 0), "z": (0, 0, 0)}[axis]; mid = (a0 + a1) / 2
    loc = {"x": (mid, c[0], c[1]), "y": (c[0], mid, c[1]), "z": (c[0], c[1], mid)}[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=abs(a1 - a0), location=loc, rotation=rot)
    return put(bpy.context.active_object, m, par, off)

def curve(pts, r, m, par, off=(0, 0, 0), poly=False):
    cu = bpy.data.curves.new("w", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 4
    if poly:
        sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
        for p, q in zip(sp.points, pts): p.co = (*q, 1)
    else:
        sp = cu.splines.new("BEZIER"); sp.bezier_points.add(len(pts) - 1)
        for p, q in zip(sp.bezier_points, pts):
            p.co = q; p.handle_left_type = p.handle_right_type = "AUTO"
    o = bpy.data.objects.new("w", cu); bpy.context.scene.collection.objects.link(o)
    o.parent = par; o.location = Vector(off); o.data.materials.append(m); return o

# ---------------- แคปซูล ----------------
def capsule(M, par, ex=None, cut=False, led_on=True, with_mount=True):
    E = ex or {}
    g = lambda k: E.get(k, (0, 0, 0))
    shells = []
    shells.append(stl("lux_body", M["black"], par, g("body")))
    shells.append(stl("lux_inlay", M["goldp"], par, g("body")))    # ตัวอักษรทองอยู่ในร่องตัวถัง → ต้องถูกตัดด้วย
    shells.append(stl("lux_bezel", M["gold"], par, g("bezel")))
    shells.append(stl("lux_cap", M["gold"], par, g("cap"), auto=40))
    stl("lux_button", M["gold"], par, g("button"))
    shells.append(stl("lux_sled", M["black2"], par, g("sled")))
    shells.append(stl("lux_sleeve", M["black2"], par, g("sleeve")))
    electronics(M, par, g("sled"), led_on)
    # ถ่าน + สปริง + แถบนิกเกิล
    o = g("cell")
    cyl("x", (0, 0), 9.3, CELL0 + 0.6, CELL1, M["cell"], par, o, 96)
    cyl("x", (0, 0), 2.6, CELL0, CELL0 + 0.6, M["nickel"], par, o, 32)
    cyl("x", (0, 0), 8.9, CELL1, CELL1 + 0.25, M["nickel"], par, o, 64)
    cyl("x", (0, 0), 8.0, CELL0 + 0.6, CELL0 + 1.2, M["nickel"], par, o, 64)
    segs, cur = [], []
    for i in range(240):
        t = i / 239; a = t * 2 * math.pi * 4.5; r = 7.2 - 3.4 * t
        p = (CELL1 + 0.3 + 1.9 * (1 - t), r * math.cos(a), r * math.sin(a))
        if cut and p[1] > 0:
            if len(cur) > 1: segs.append(cur)
            cur = []
        else:
            cur.append(p)
    if len(cur) > 1: segs.append(cur)
    for sg in segs:
        curve(sg, 0.35, M["steel"], par, g("cap"), poly=True)
    cube(39.6, 93.1, -0.9, 0.9, 9.58, 9.73, M["nickel"], par, g("sleeve"))
    cube(38.6, 39.6, -2.2, 2.2, -0.1, 0.1, M["nickel"], par, g("sled"))     # แผ่นขั้ว +
    if with_mount:
        stl("lux_cradle", M["black"], par, g("cradle"))
        for mx in (40.0, 80.0):
            cyl("z", (mx, 0), 3.0, -21.9, -17.9, M["nickel"], par, g("cradle"), 48)
    return shells

def electronics(M, par, o, led_on):
    # แผ่นปริ้นต์ 13×7
    cube(XC(1) - 1.57, XC(13) + 1.57, -9.2, 9.2, ZB - 1.6, ZB, M["perf"], par, o, 0.2)
    for c in range(1, 14):
        for r in range(7):
            y = -7.62 + 2.54 * r
            cyl("z", (XC(c), y), 0.55, ZB - 0.02, ZB + 0.03, M["pin"], par, o, 12)
    # header + XIAO
    for s in (-1, 1):
        cube(XC(1) - 1.27, XC(7) + 1.27, s * 7.62 - 1.25, s * 7.62 + 1.25, ZB, PCB0, M["plast"], par, o, 0.2)
        for k in range(7):
            cyl("z", (XC(1 + k), s * 7.62), 0.32, ZB - 2.5, PCB0 + 1.6, M["pin"], par, o, 8)
    cube(X0, X0 + 21.0, -8.9, 8.9, PCB0, PCB0 + 1.0, M["pcb"], par, o, 0.3)
    cube(X0 + 7.5, X0 + 19.0, -6.7, 6.7, PCB0 + 1.0, PCB0 + 3.15, M["steel"], par, o, 0.3)
    cube(X0 - 1.1, X0 + 6.25, -4.47, 4.47, PCB0 + 1.0, PCB0 + 4.16, M["steel"], par, o, 1.2)
    cube(X0 + 19.2, X0 + 20.8, -2.9, 2.9, PCB0 + 1.0, PCB0 + 1.6, M["plast"], par, o, 0.1)
    for s in (-1, 1):
        cube(X0 + 6.2, X0 + 9.2, s * 7.4 - 1.0, s * 7.4 + 1.0, PCB0 + 1.0, PCB0 + 1.7, M["plast"], par, o, 0.2)
    # ชิ้นท้ายบอร์ด จากแผนบัดกรี perfboard_lux.json (ตรงกับที่ตรวจแล้ว)
    import json
    L = json.load(open(os.path.join(STL, "perfboard_lux.json"), encoding="utf-8"))["parts"]
    H = lambda c, r: (XC(c), -7.62 + 2.54 * (r - 1))
    for name, pins in L.items():
        pts = [H(p[0], p[1]) for p in pins]
        if name[0] == "R":
            (xa, ya), (xb, yb) = pts
            cyl("z", (xa, ya), 1.15, ZB + 0.6, ZB + 6.9, M["res"], par, o, 24)
            mx, my = (xa + xb) / 2, (ya + yb) / 2
            curve([(xa, ya, ZB), (xa, ya, ZB + 7.6), (mx, my, ZB + 8.7), (xb, yb, ZB + 7.6), (xb, yb, ZB)], 0.25, M["steel"], par, o)
        elif name[0] == "C" and not name.startswith("CABLE"):
            (xa, ya), (xb, yb) = pts; mx, my = (xa + xb) / 2, (ya + yb) / 2
            horiz = abs(xa - xb) > 0.1
            cube(mx - (2.0 if horiz else 0.9), mx + (2.0 if horiz else 0.9), my - (0.9 if horiz else 2.0), my + (0.9 if horiz else 2.0),
                 ZB + 0.8, ZB + 3.6, M["cap"], par, o, 0.5)
        elif name.startswith("Q1"):
            x = pts[0][0]; y0, y1 = pts[0][1], pts[-1][1]
            cube(x - 0.6, x + 0.6, y0 - 1.3, y1 + 1.0, ZB + 0.4, ZB + 7.5, M["pcbb"], par, o, 0.2)
            cube(x + 0.6, x + 1.5, (y0 + y1) / 2 - 1.5, (y0 + y1) / 2 + 1.5, ZB + 4.0, ZB + 5.2, M["plast"], par, o, 0.1)
        elif name.startswith("SW"):
            xs = XC(11.5); ys = -7.62 + 2.54 * 3
            cube(xs - 3, xs + 3, ys - 3, ys + 3, ZB, ZB + 3.5, M["plast"], par, o, 0.3)
            cube(xs - 3.05, xs + 3.05, ys - 3.05, ys + 3.05, ZB + 3.3, ZB + 3.6, M["steel"], par, o)
            cyl("z", (xs, ys), 1.75, ZB + 3.5, ZB + 13.0, M["plast"], par, o, 32)
        elif name.startswith("W"):                                   # สายแบตใต้บอร์ด (BAT+ / BAT−)
            (xa, ya), (xb, yb) = pts
            curve([(xa, ya, ZB - 2.6), (xb, yb, ZB - 2.6)], 0.4, M["wr"], par, o, poly=True)
        elif name.startswith("CABLE"):
            cols = (M["wbl"], M["wy"], M["wr"], M["cablem"], M["wr"], M["wy"])
            for k, (x, y) in enumerate(pts):
                side = 9.9 if y > 0 else -9.9
                curve([(26.5 + 0.35 * (k - 2.5), 3.0, -12.0), (26.5, 3.0 + 0.3 * (k - 2.5), -8.8), (x, side, ZB - 2.6), (x, side, ZB + 1.4), (x, y, ZB + 1.6), (x, y, ZB - 0.5)],
                      0.28, cols[k % 6], par, o)
    # BMS + สาย
    cube(6.0, 36.0, -6.3, -1.8, -10.8, -9.8, M["pcbb"], par, o, 0.2)
    cube(14, 17, -5.5, -2.6, -9.8, -9.0, M["plast"], par, o); cube(22, 26, -5.5, -2.6, -9.8, -9.0, M["plast"], par, o)
    curve([(36, -4, -9.6), (38.5, -4.0, -8.5), (39.9, -1.5, -0.6)], 0.4, M["wr"], par, o)

def light_pipes(M, par, o, led_on):
    return   # rev5: ตัด LED และท่อแสงออกจากแคปซูลแล้ว
    for s in (-1, 1):
        mat_pipe = (M["glowr"] if s < 0 else M["glow"]) if led_on else M["clear"]    # แดง = ชาร์จ, ส้ม = สถานะ (ทั้งคู่เรืองเมื่อเปิดไฟ)
        cyl("z", (7.1, s * 5.8), 1.0, PCB0 + 1.7, 13.8, mat_pipe, par, o, 32)     # ตำแหน่ง LED ตรงกับ make_lux P["led"]

def cable_run(M, par, to_z=-31.0):
    curve([(26.5, 3.0, -14.0), (26.5, 3.0, -22.0), (26.5, 3.0, to_z)], 2.0, M["cablem"], par, poly=True)

def pod_set(M, par, off=(0, 0, 0)):
    stl("lux_pod", M["black"], par, off)
    for mx in (40.0, 80.0):
        cyl("z", (mx, 0), 3.0, -28.3, -24.3, M["nickel"], par, off, 48)
    cube(46, 56, -5, 5, -37.0, -36.0, M["pcbb"], par, off, 0.2)          # SHT40 ชิดช่องระบาย

def probes(M, par, top_y=-13.0):
    # โพรบ capacitive (แผ่นดำ) + DS18B20 สแตนเลส ลงแมทจากใต้ pod
    x1, x2 = 38.0, 68.0
    cube(x1 - 11.5, x1 + 11.5, top_y - 98, top_y - 30, -32.0, -30.4, M["pcb"], par, (0, 0, 0), 0.3)
    cube(x1 - 11.5, x1 + 11.5, top_y - 30, top_y - 8, -32.4, -29.4, M["black2"], par, (0, 0, 0), 0.6)
    cyl("y", (x2, -31), 3.0, top_y - 75, top_y - 25, M["steel"], par, (0, 0, 0), 32)
    curve([(x1, top_y - 8, -31), (x1, top_y + 2, -31), (x1 + 4, top_y + 6, -31)], 1.2, M["cablem"], par)
    curve([(x2, top_y - 25, -31), (x2, top_y - 4, -31), (x2 - 4, top_y + 6, -31)], 1.2, M["cablem"], par)

# ---------------- กล่อง XL ----------------
def xl_box(M, par, lid=True, soil_z=92.0):
    stl("box_body", M["boxc"], par, auto=40)
    if lid:
        stl("box_lid", M["boxc"], par, auto=40); stl("box_handle", M["boxc"], par)
        stl("box_handle_caps", M["latch"], par); stl("box_mesh", M["mesh"], par)
    stl("box_latches", M["latch"], par)
    # แมท: ทรงสอบตามผนังใน
    bpy.ops.mesh.primitive_cube_add(size=1); s = bpy.context.active_object
    W2 = 4.4   # ผนังสองข้าง 2.2 มม. (ตรงกับ make_box_xl.py)
    bot = (352 - W2, 252 - W2); top_at = lambda z: (352 - W2 + (370 - 352) * (z - 4) / 172, 252 - W2 + (270 - 252) * (z - 4) / 172)
    import bmesh
    bm = bmesh.new(); vs = []
    for z in (2.8, soil_z):
        l, w = top_at(z) if z > 3 else bot
        for (sx, sy) in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            vs.append(bm.verts.new((sx * (l / 2 - 14), sy * (w / 2 - 14), z)))
    bm.faces.new(vs[:4][::-1]); bm.faces.new(vs[4:])
    for i in range(4):
        j = (i + 1) % 4; bm.faces.new((vs[i], vs[j], vs[4 + j], vs[4 + i]))
    bm.to_mesh(s.data); bm.free()
    put(s, M["soil"], par, smooth=False)
    b = s.modifiers.new("bev", "BEVEL"); b.width = 13; b.segments = 6; b.limit_method = "ANGLE"
    d = s.modifiers.new("disp", "DISPLACE")
    tex = bpy.data.textures.new("n", "CLOUDS"); tex.noise_scale = 6.0; d.texture = tex; d.strength = 1.6
    s.modifiers.new("sub", "SUBSURF").levels = 2

def mount_matrix(zc=132.0):
    # ผนังด้านสั้น +X: สอบ 3.0° · แกนเครื่อง: X→+Y กล่อง, Y→+Z (ขึ้นตามผนัง), Z→ แนวตั้งฉากผนังออก
    ang = math.atan2(9.0, 172.0)
    n = Vector((math.cos(ang), 0, -math.sin(ang))); up = Vector((math.sin(ang), 0, math.cos(ang))); along = Vector((0, 1, 0))
    xw = 176.0 + (zc - 4.0) * 9.0 / 172.0
    origin = Vector((xw, 0, zc)) + n * 22.0 - along * 56.0
    R3 = Matrix((along, up, n)).transposed()
    return Matrix.Translation(origin) @ R3.to_4x4()

# ---------------- ฉาก ----------------
def look(sc, cam_loc, target, lens=60, fstop=None, focus=None):
    cam = bpy.data.cameras.new("cam"); cam.lens = lens
    co = bpy.data.objects.new("cam", cam); sc.collection.objects.link(co); sc.camera = co
    co.location = cam_loc; co.rotation_euler = (Vector(target) - Vector(cam_loc)).to_track_quat("-Z", "Y").to_euler()
    if fstop:
        cam.dof.use_dof = True; cam.dof.aperture_fstop = fstop; cam.dof.focus_distance = focus or (Vector(target) - Vector(cam_loc)).length
    return co

def area(sc, name, loc, target, size, energy, color=(1, 1, 1), shape="RECTANGLE", sy=None):
    l = bpy.data.lights.new(name, "AREA"); l.size = size; l.energy = energy; l.color = color
    if sy: l.shape = shape; l.size_y = sy
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o

def dark_studio(sc, t, floor_z):
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.004, 0.005, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    # ฉากโค้ง (sweep)
    bpy.ops.mesh.primitive_plane_add(size=3, location=(t.x, t.y + 0.4, floor_z))
    fl = bpy.context.active_object; fl.data.materials.append(MATS["พื้นมัน"])
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.subdivide(number_cuts=40); bpy.ops.object.mode_set(mode="OBJECT")
    for v in fl.data.vertices:
        yy = v.co.y
        if yy > 0.25: v.co.z = (yy - 0.25) ** 2 * 1.6
    for p in fl.data.polygons: p.use_smooth = True
    T = Vector(t)
    area(sc, "key", T + Vector((-0.22, -0.28, 0.40)), T, 0.40, 7.0, (1.0, 0.97, 0.92))
    area(sc, "rimL", T + Vector((-0.40, 0.22, 0.12)), T, 0.05, 6.0, (1, 0.94, 0.85), "RECTANGLE", 0.6)
    area(sc, "rimR", T + Vector((0.40, 0.20, 0.14)), T, 0.05, 7.0, (0.95, 0.97, 1.0), "RECTANGLE", 0.6)
    area(sc, "top", T + Vector((0.05, 0.05, 0.50)), T, 0.6, 1.6, (1, 1, 1))
    area(sc, "front", T + Vector((0.22, -0.45, 0.06)), T, 0.25, 1.2, (1, 0.96, 0.9))

def room_studio(sc, t, floor_z):
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.82, 0.83, 0.86, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.35
    bpy.ops.mesh.primitive_plane_add(size=6, location=(t.x, t.y, floor_z))
    bpy.context.active_object.data.materials.append(MATS["โต๊ะไม้"])
    T = Vector(t)
    area(sc, "key", T + Vector((-0.7, -0.9, 1.1)), T, 1.2, 160, (1.0, 0.97, 0.92))
    area(sc, "fill", T + Vector((1.0, -0.5, 0.4)), T, 1.0, 45, (0.92, 0.95, 1.0))
    area(sc, "rim", T + Vector((0.3, 1.0, 0.9)), T, 0.8, 70)

def render(sc, name):
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True); print("wrote", sc.render.filepath, flush=True)

def cutter(par, shells):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(55, 60, 0)); c = bpy.context.active_object
    c.scale = (300, 120, 300); c.parent = par; c.hide_render = True; c.display_type = "WIRE"
    for s in shells:
        b = s.modifiers.new("cut", "BOOLEAN"); b.operation = "DIFFERENCE"; b.object = c; b.solver = "EXACT"

def mm(par, v):
    return par.matrix_world @ Vector(v)

# ---------------- มุมกล้อง ----------------
def view_hero(name="1_LUX_hero"):
    sc = reset(); M = materials(); D = empty("DEV")
    capsule(M, D); light_pipes(M, D, (0, 0, 0), True)
    bpy.context.view_layer.update()
    t = mm(D, (52, 0, -2)); dark_studio(sc, t, -0.015)      # แคปซูลวางพื้น: ก้นที่ z=-15 มม.
    look(sc, mm(D, (-95, -175, 95)), t, 70, fstop=4.0); render(sc, name)

def view_front(name="2_LUX_หน้า_USB-C"):
    sc = reset(); M = materials(); D = empty("DEV")
    capsule(M, D); light_pipes(M, D, (0, 0, 0), True)
    bpy.context.view_layer.update()
    t = mm(D, (2, 0, 1)); dark_studio(sc, t, -0.015)
    look(sc, mm(D, (-150, -85, 60)), t, 105, fstop=8.0); render(sc, name)

def view_cutaway(name="3_LUX_ผ่าครึ่ง_ภายใน"):
    sc = reset(); M = materials(); D = empty("DEV")
    capsule(M, D, led_on=True, cut=True)
    light_pipes(M, D, (0, 0, 0), True)
    bpy.context.view_layer.update()
    # ตัดทุกชิ้น MESH ในแคปซูล (สายเส้นโค้ง CURVE ตัดด้วย Boolean ไม่ได้ จึงยังโชว์เต็มเส้น — ข้อจำกัดของภาพผ่าครึ่ง)
    for o in [c for c in D.children_recursive if c.type == "CURVE"]:     # สายเป็น CURVE → แปลงเป็น MESH ให้ Boolean ตัดได้
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.convert(target="MESH")
    meshes = [o for o in D.children_recursive if o.type == "MESH"]
    cutter(D, meshes)
    bpy.context.view_layer.update()
    t = mm(D, (55, 0, -3)); dark_studio(sc, t, -0.015)
    look(sc, mm(D, (45, 190, 120)), t, 50, fstop=11.0); render(sc, name)

def view_explode(name="4_LUX_แยกชิ้น"):
    sc = reset(); M = materials(); D = empty("DEV")
    ex = dict(body=(0, 0, 46), bezel=(-16, 0, 46), button=(0, 0, 66), cap=(34, 0, 0), cell=(17, 0, 0), sleeve=(0, 0, 0),
              cradle=(0, 0, -30), sled=(-0, 0, 0))
    capsule(M, D, ex)
    light_pipes(M, D, (0, 0, 46), True)
    pod_set(M, D, (0, 0, -62))
    bpy.context.view_layer.update()
    t = mm(D, (60, 0, -18)); dark_studio(sc, t, -0.101)
    look(sc, mm(D, (-70, -300, 120)), t, 50, fstop=16); render(sc, name)

def view_zoom(name="7_LUX_zoom_จุดติดกล่อง"):
    """Close-up: cradle + magnets + cable through Ø6 hole + probe/DS18B20 down into soil (outside wall, box transparent)."""
    sc = reset(); M = materials(); B = empty("BOX")
    xl_box(M, B)
    D = empty("DEV", B); D.matrix_parent_inverse = Matrix.Identity(4); D.matrix_basis = mount_matrix()
    capsule(M, D); light_pipes(M, D, (0, 0, 0), True); cable_run(M, D); pod_set(M, D)
    probes(M, D)
    bpy.context.view_layer.update()
    t = mm(D, (30, -40, -20)); room_studio(sc, t, 0.0)           # แท่นติด + pod + โพรบ capacitive/DS18B20 ใต้ pod
    cam = mm(D, (-70, -10, 270))
    look(sc, cam, t, 70, fstop=8.0, focus=(Vector(t) - Vector(cam)).length)
    render(sc, name)

def view_route(name="8_LUX_เดินสาย_แคปซูล_ถึง_pod"):
    """Exploded side view: body/button lifted along the cable axis; 6-core cable from perfboard pads through
    cradle Ø6 hole, through wall (2.2 mm, z -24.2..-22), to pod inside. Schematic: hole/cable diameters approximate."""
    sc = reset(); M = materials(); D = empty("DEV")
    ex = dict(body=(0, 0, 22), bezel=(0, 0, 22), button=(0, 0, 34), cap=(0, 0, 0), cell=(0, 0, 0), sleeve=(0, 0, 0),
              cradle=(0, 0, 0), sled=(0, 0, 0))
    capsule(M, D, ex, with_mount=False)                    # ไม่วาดแท่นดำ เพื่อให้เห็นสายลงรู Ø6 และ pod
    light_pipes(M, D, (0, 0, 22), True)
    pod_set(M, D)
    hx, hy, hr, z0, z1 = 26.5, 3.0, 3.0, -24.2, -22.0                        # รู Ø6 ตรงทางสาย (แผ่นรอบรูแยกเป็น 4 ชิ้น)
    cube(-20, hx - hr, -60, 60, z0, z1, M["boxc"], D)
    cube(hx + hr, 130, -60, 60, z0, z1, M["boxc"], D)
    cube(hx - hr, hx + hr, -60, hy - hr, z0, z1, M["boxc"], D)
    cube(hx - hr, hx + hr, hy + hr, 60, z0, z1, M["boxc"], D)
    # 6 แกน: SDA, SCL, MOIST(AOUT), GND, 3V3S(VCC), DQ — จุดบัดกรีบนแผ่น perfboard → ลงสายผ่านรูแท่น (x26.5,y3.0)
    pads = [("SDA", 11, 1, M["wy"]), ("SCL", 12, 1, M["wbl"]), ("MOIST", 13, 1, M["wg"]),
            ("GND", 11, 2, M["cablem"]), ("VCC", 12, 2, M["wr"]), ("DQ", 12, 6, M["wy"])]
    for k, (nm, col, row, mt) in enumerate(pads):
        a = 2 * math.pi * k / 6
        bx, by = 26.5 + 1.1 * math.cos(a), 3.0 + 1.1 * math.sin(a)
        px, py = LP.XC(col), -7.62 + 2.54 * (row - 1)
        curve([(px, py, ZB - 2.6), (px, py, ZB - 5.0), (bx, by, -10.0), (bx, by, -22.0), (bx, by, -31.0)], 0.32, mt, D, poly=True)
    bpy.context.view_layer.update()
    t = mm(D, (45, 0, -18)); room_studio(sc, t, 0.0)          # จุดผ่านผนัง: สาย 6 แกนลงรูแล้วเข้า pod
    cam = mm(D, (-150, -300, -40))                           # ถอยออกให้เห็นทั้ง แคปซูล-ผนัง-pod
    look(sc, cam, t, 40, fstop=22.0, focus=(Vector(t) - Vector(cam)).length)
    render(sc, name)

def view_podzoom(name="9_LUX_ซูมสายที่_pod", side=-1):
    """Close-up of the 6-core cable entering the pod (wall hidden so the entry point is visible)."""
    sc = reset(); M = materials(); D = empty("DEV")
    ex = dict(body=(0, 0, 22), bezel=(0, 0, 22), button=(0, 0, 34))
    capsule(M, D, ex, with_mount=False)
    pod_set(M, D)
    pads = [(26.5 + 1.1 * math.cos(2 * math.pi * k / 6), 3.0 + 1.1 * math.sin(2 * math.pi * k / 6)) for k in range(6)]
    cols = [M["wy"], M["wbl"], M["wg"], M["cablem"], M["wr"], M["wy"]]
    for (bx, by), mt in zip(pads, cols):
        curve([(bx, by, -10.0), (bx, by, -22.0), (bx, by, -31.0)], 0.32, mt, D, poly=True)
    bpy.context.view_layer.update()
    t = mm(D, (26.5, 3.0, -28)); room_studio(sc, t, 0.0)
    cam = mm(D, (-30, -110, -10)) if side < 0 else mm(D, (-20, 95, -4))   # side=+1: มุมจากอีกด้านของแกนสาย
    look(sc, cam, t, 85, fstop=8.0, focus=(Vector(t) - Vector(cam)).length)
    render(sc, name)

def view_box(name="5_LUX_ติดกล่อง_XL_T02", close=False):
    sc = reset(); M = materials(); B = empty("BOX")
    xl_box(M, B)
    D = empty("DEV", B); D.matrix_parent_inverse = Matrix.Identity(4); D.matrix_basis = mount_matrix()
    capsule(M, D); light_pipes(M, D, (0, 0, 0), True); cable_run(M, D); pod_set(M, D)
    probes(M, D)
    bpy.context.view_layer.update()
    if not close:
        t = Vector((0.08, 0.0, 0.10)); room_studio(sc, t, 0.0)
        look(sc, Vector((0.62, -0.46, 0.34)), t, 38)
    else:
        t = mm(D, (55, 0, 0)); room_studio(sc, t, 0.0)
        look(sc, mm(D, (-40, 120, 260)), t, 55, fstop=5.6)
    render(sc, name)

if "hero" in VIEWS: view_hero()
if "front" in VIEWS: view_front()
if "cutaway" in VIEWS: view_cutaway()
if "explode" in VIEWS: view_explode()
if "box" in VIEWS: view_box()
if "zoom" in VIEWS: view_zoom()
if "route" in VIEWS: view_route()
if "podzoom" in VIEWS: view_podzoom()
if "podzoom2" in VIEWS: view_podzoom("10_LUX_ซูมสายที่_pod_มุม2", side=1)
if "boxclose" in VIEWS: view_box("6_LUX_ติดกล่อง_ใกล้", close=True)
