# แผนบัดกรีแผ่นอเนกประสงค์ 13×7 รู สำหรับแคปซูล LUX (XIAO ซ้อนบนขา header) + ตรวจวงจรเทียบ config.h
# มองด้านบน: คอลัมน์ 1..13 จากหน้า (USB-C) → ท้าย, แถว 1..7 (แถว 1 = ฝั่ง D0..D6, แถว 7 = ฝั่ง 5V/GND/3V3)
# พิกัดเครื่อง: X = 5.63 + 2.54(c−1), Y = −7.62 + 2.54(r−1)
import json, math, re, sys
import cairocffi as cairo

COLS, ROWS = 13, 7
XIAO_D = ["D0", "D1", "D2", "D3", "D4", "D5", "D6"]            # แถว 1 คอลัมน์ 1→7
XIAO_P = ["5V", "GND", "3V3", "D10", "D9", "D8", "D7"]         # แถว 7 คอลัมน์ 1→7
NET = {"D0": "ADC_BAT", "D1": "MOIST", "D2": "BTN", "D3": "DQ", "D4": "SDA", "D5": "SCL", "D10": "GATE_MCU",
       "GND": "GND", "3V3": "3V3"}
PARTS = {
    "XIAO": [(i + 1, 1, NET.get(p), p) for i, p in enumerate(XIAO_D)] + [(i + 1, 7, NET.get(p), p) for i, p in enumerate(XIAO_P)],
    "Q1 AO3401 (บอร์ดแปลง SOT-23 ตั้ง)": [(9, 5, "GATE", "G"), (9, 6, "3V3", "S"), (9, 7, "3V3S", "D")],
    "R1 1M": [(8, 2, "VBAT", "a"), (9, 2, "ADC_BAT", "b")],
    "R2 1M": [(8, 1, "ADC_BAT", "a"), (9, 1, "GND", "b")],
    "C1 100nF": [(10, 1, "ADC_BAT", "a"), (10, 2, "GND", "b")],
    "R4 1k": [(8, 4, "GATE_MCU", "a"), (8, 5, "GATE", "b")],
    "R3 100k": [(8, 6, "GATE", "a"), (8, 7, "3V3", "b")],
    "R5 100k": [(9, 3, "BTN", "a"), (9, 4, "3V3", "b")],
    "R6 4.7k": [(10, 6, "3V3S", "a"), (11, 6, "DQ", "b")],
    "C2 10µF MLCC": [(10, 7, "3V3S", "a"), (11, 7, "GND", "b")],
    "C3 100nF": [(12, 7, "3V3S", "a"), (13, 7, "GND", "b")],
    "SW 6×6×13 (ขาทแยง)": [(10, 3, "BTN", "1"), (13, 5, "GND", "2"), (10, 5, None, "ขายึด"), (13, 3, None, "ขายึด")],
    "CABLE 6 แกน (สอดจากใต้)": [(11, 1, "SDA", "SDA"), (12, 1, "SCL", "SCL"), (13, 1, "MOIST", "AOUT"), (11, 2, "GND", "GND"),
                               (12, 2, "3V3S", "VCC"), (12, 6, "DQ", "DQ")],
    "W BAT ใต้ XIAO": [(3, 3, "VBAT", "BAT+ / BMS P+"), (3, 4, "GND", "BAT− / BMS P−")],
}
TWO_LEG = [k for k in PARTS if k[0] in "RC" and len(PARTS[k]) == 2]
errs, holes = [], {}
for part, pins in PARTS.items():
    for c, r, n, p in pins:
        if not (1 <= c <= COLS and 1 <= r <= ROWS): errs.append(f"{part}.{p} นอกบอร์ด ({c},{r})")
        if (c, r) in holes: errs.append(f"รูซ้ำ ({c},{r}): {holes[(c, r)]} กับ {part}.{p}")
        holes[(c, r)] = f"{part}.{p}"
nets = {}
for part, pins in PARTS.items():
    for c, r, n, p in pins:
        if n: nets.setdefault(n, []).append((c, r, part, p))
for n, h in nets.items():
    if len(h) < 2: errs.append(f"net {n} มีจุดเดียว")
# เทียบเฟิร์มแวร์
cfg = open(sys.argv[1], encoding="utf-8").read()
GPIO = {"D0": 0, "D1": 1, "D2": 2, "D3": 21, "D4": 22, "D5": 23, "D10": 18}
for name, net in {"PIN_BAT": "ADC_BAT", "PIN_MOIST": "MOIST", "PIN_BTN": "BTN", "PIN_1WIRE": "DQ", "PIN_SDA": "SDA", "PIN_SCL": "SCL", "PIN_SENS_EN": "GATE_MCU"}.items():
    g = int(re.search(rf"#define {name}\s+(\d+)", cfg).group(1))
    x = [p for (c, r, n, p) in PARTS["XIAO"] if n == net]
    if not x or GPIO.get(x[0]) != g: errs.append(f"{name}=GPIO{g} ≠ {x}")
legs = lambda k: {p: n for (c, r, n, p) in PARTS[k]}
q = legs("Q1 AO3401 (บอร์ดแปลง SOT-23 ตั้ง)")
if (q["S"], q["D"], q["G"]) != ("3V3", "3V3S", "GATE"): errs.append("AO3401 กลับทิศ")
if set(legs("R3 100k").values()) != {"3V3", "GATE"}: errs.append("R3 ต้อง gate↔3V3")
if set(legs("R6 4.7k").values()) != {"3V3S", "DQ"}: errs.append("R6 ต้องดึงขึ้นไฟเซนเซอร์")
if "3V3" in legs("CABLE 6 แกน (สอดจากใต้)").values(): errs.append("สายเซนเซอร์ต่อ 3V3 ตรง")
if set(legs("R1 1M").values()) != {"VBAT", "ADC_BAT"} or set(legs("R2 1M").values()) != {"ADC_BAT", "GND"}: errs.append("ตัวแบ่งแบตผิด")
sw = legs("SW 6×6×13 (ขาทแยง)")
if {sw["1"], sw["2"]} != {"BTN", "GND"}: errs.append("สวิตช์ต้อง BTN↔GND")
# ตัวสวิตช์ทับรู (6×6 กลาง X(11.5),Y(4))
for c in (11, 12):
    for r in (3, 4, 5):
        if (c, r) in holes: errs.append(f"{holes[(c, r)]} อยู่ใต้ตัวสวิตช์")
for k in ((10, 4), (13, 4)):
    if k in holes: errs.append(f"{holes[k]} อยู่ใต้ตัวสวิตช์")
# ใต้ XIAO (คอลัมน์ 1–7 แถว 2–6) มีได้แค่รูสาย
for (c, r), who in holes.items():
    if c <= 7 and 2 <= r <= 6 and not who.startswith("W "): errs.append(f"{who} อยู่ใต้ XIAO")
# ชิ้น 2 ขาต้องเป็นรูติดกัน (ตั้งชิ้น)
for k in TWO_LEG:
    (c1, r1, *_), (c2, r2, *_) = PARTS[k]
    if abs(c1 - c2) + abs(r1 - r2) != 1: errs.append(f"{k} ขาไม่ติดกัน")
# สายใต้บอร์ด MST
wires = []
for n, h in nets.items():
    pts = [(c, r) for c, r, *_ in h]; done = [pts[0]]; rest = pts[1:]
    while rest:
        a, b = min(((a, b) for a in done for b in rest), key=lambda e: abs(e[0][0] - e[1][0]) + abs(e[0][1] - e[1][1]))
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 and any(a in [(x[0], x[1]) for x in PARTS[k]] and b in [(x[0], x[1]) for x in PARTS[k]] for k in PARTS):
            pass
        wires.append((n, a, b)); done.append(b); rest.remove(b)
# สายไขว้กัน (บนแผ่นเดียวกัน ต้องหุ้มฉนวน/จัดเส้นใหม่) — ตรวจเส้นตรงระหว่างรู
def _cross(p1, p2, p3, p4):
    def o(a, b, c): return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    if len({p1, p2, p3, p4}) < 4: return False          # ใช้รูร่วมกัน = ไม่นับ
    d1, d2, d3, d4 = o(p3, p4, p1), o(p3, p4, p2), o(p1, p2, p3), o(p1, p2, p4)
    return d1 * d2 < 0 and d3 * d4 < 0
crossings = []
for i in range(len(wires)):
    for j in range(i + 1, len(wires)):
        (_, a1, b1), (_, a2, b2) = wires[i], wires[j]
        if _cross(a1, b1, a2, b2): crossings.append(f"{wires[i][0]} x {wires[j][0]}: {a1}-{b1} / {a2}-{b2}")
COL = {"GND": (0.1, 0.1, 0.1), "3V3": (0.85, 0.1, 0.1), "3V3S": (0.95, 0.45, 0.0), "VBAT": (0.75, 0.0, 0.5),
       "ADC_BAT": (0.5, 0.3, 0.8), "GATE": (0.2, 0.6, 0.2), "GATE_MCU": (0.1, 0.45, 0.1), "SDA": (0.1, 0.4, 0.9),
       "SCL": (0.0, 0.7, 0.8), "MOIST": (0.6, 0.45, 0.1), "DQ": (0.9, 0.75, 0.0), "BTN": (0.95, 0.4, 0.7)}

def draw(path, title, under=False):
    S = 52; W, H = COLS * S + 330, ROWS * S + 150
    sf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); cx = cairo.Context(sf)
    cx.set_source_rgb(1, 1, 1); cx.paint(); cx.select_font_face("Loma"); cx.set_font_size(15)
    ox, oy = 40, 60
    def P(c, r):
        cc = (COLS + 1 - c) if under else c
        return ox + (cc - 0.5) * S, oy + (r - 0.5) * S
    cx.set_source_rgb(0.80, 0.70, 0.45); cx.rectangle(ox, oy, COLS * S, ROWS * S); cx.fill()
    cx.set_source_rgb(0, 0, 0); cx.move_to(ox, 30); cx.show_text(title)
    if not under:
        x0, y0 = P(0.5, 0.5); x1, y1 = P(7.5, 7.5)
        cx.set_source_rgba(0.1, 0.1, 0.1, 0.22); cx.rectangle(x0, y0, x1 - x0, y1 - y0); cx.fill()
        cx.set_source_rgb(0, 0, 0); cx.move_to(*P(1.6, 4.1)); cx.show_text("XIAO (บนขา header) · USB-C ด้านคอลัมน์ 1")
        x0, y0 = P(10.32, 2.82); x1, y1 = P(12.68, 5.18); cx.set_source_rgba(0, 0, 0, 0.18); cx.rectangle(x0, y0, x1 - x0, y1 - y0); cx.fill()
        cx.set_source_rgb(0, 0, 0); cx.move_to(*P(10.75, 4.15)); cx.show_text("ตัวสวิตช์")
    else:
        for n, a, b in wires:
            cx.set_source_rgb(*COL.get(n, (0.3, 0.3, 0.3))); cx.set_line_width(5)
            (xa, ya), (xb, yb) = P(*a), P(*b); mx, my = (xa + xb) / 2, (ya + yb) / 2 - 0.12 * abs(xa - xb)
            cx.move_to(xa, ya); cx.curve_to(mx, my, mx, my, xb, yb); cx.stroke()
    for c in range(1, COLS + 1):
        for r in range(1, ROWS + 1):
            x, y = P(c, r); cx.set_source_rgb(0.55, 0.45, 0.25); cx.arc(x, y, 6, 0, 2 * math.pi); cx.fill()
    for part, pins in PARTS.items():
        for c, r, n, p in pins:
            x, y = P(c, r); cx.set_source_rgb(*COL.get(n, (0.6, 0.6, 0.6))); cx.arc(x, y, 10, 0, 2 * math.pi); cx.fill()
            cx.set_source_rgb(1, 1, 1); cx.set_font_size(9)
            lab = p if part == "XIAO" else ("สาย" if part.startswith("CABLE") else part.split()[0])
            te = cx.text_extents(lab); cx.move_to(x - te[2] / 2, y + 3); cx.show_text(lab); cx.set_font_size(15)
    cx.set_source_rgb(0, 0, 0); cx.set_font_size(12)
    for c in range(1, COLS + 1):
        x, _ = P(c, 1); cx.move_to(x - 5, oy + ROWS * S + 18); cx.show_text(str(c))
    for r in range(1, ROWS + 1):
        _, y = P(1, r); cx.move_to(ox - 20 if not under else ox + COLS * S + 6, y + 4); cx.show_text(str(r))
    lx, ly = ox + COLS * S + 40, oy; cx.set_font_size(13)
    for n, c in COL.items():
        cx.set_source_rgb(*c); cx.rectangle(lx, ly, 18, 12); cx.fill(); cx.set_source_rgb(0, 0, 0); cx.move_to(lx + 26, ly + 11); cx.show_text(n); ly += 22
    sf.write_to_png(path)

if __name__ == "__main__":
    out = sys.argv[2] if len(sys.argv) > 2 else "."
    draw(f"{out}/แผ่นปริ้นต์LUX_ด้านบน.png", "LUX 13×7 ด้านบน — คอลัมน์ 1 = ฝั่ง USB-C, แถว 1 = ฝั่ง D0..D6")
    draw(f"{out}/แผ่นปริ้นต์LUX_ด้านล่าง.png", "LUX ด้านล่าง: สายหุ้มฉนวนจุดต่อจุด (กลับซ้ายขวาแล้ว = ตรงตอนพลิกบอร์ด)", under=True)
    rep = {"errors": errs, "parts": {k: [(c, r, n, p) for c, r, n, p in v] for k, v in PARTS.items()},
           "wires": [f"{n}: ({a[0]},{a[1]}) → ({b[0]},{b[1]})" for n, a, b in wires], "crossings": crossings}
    print("สายไขว้:", len(crossings), crossings[:5])
    json.dump(rep, open(f"{out}/perfboard_lux.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("ERRORS:", errs or "ไม่มี", "|", len(wires), "เส้น")
