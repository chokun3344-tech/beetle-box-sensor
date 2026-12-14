# แผนบัดกรีแผ่นปริ้นต์อเนกประสงค์ 16×8 รู (มองด้านบน, USB ไปทางขวา) + ตรวจวงจรอัตโนมัติเทียบเฟิร์มแวร์ config.h
# คอลัมน์ 1..16 ซ้าย→ขวา (X = 4.97 + 2.54(c-1) มม. ในพิกัดเครื่อง), แถว 1..8 ล่าง→บน (Y = 0.74 + 2.54(r-1))
import json, math, re, sys
import cairocffi as cairo

# ---------- ชิ้นบนบอร์ด: ขา → (คอลัมน์, แถว, net) ----------
XIAO_TOP = ["D0", "D1", "D2", "D3", "D4", "D5", "D6"]          # แถว 8, คอลัมน์ 16→10
XIAO_BOT = ["5V", "GND", "3V3", "D10", "D9", "D8", "D7"]       # แถว 2, คอลัมน์ 16→10
NET_OF_XIAO = {"D0": "ADC_BAT", "D1": "MOIST", "D2": "BTN", "D3": "DQ", "D4": "SDA", "D5": "SCL", "D10": "GATE",
               "GND": "GND", "3V3": "3V3", "5V": None, "D6": None, "D7": None, "D8": None, "D9": None}
PARTS = {
    "XIAO": [(16 - i, 8, NET_OF_XIAO[p], p) for i, p in enumerate(XIAO_TOP)] +
            [(16 - i, 2, NET_OF_XIAO[p], p) for i, p in enumerate(XIAO_BOT)],
    "J1 I2C (XH 4P)": [(2, 8, "GND", "1 GND"), (3, 8, "3V3S", "2 VCC"), (4, 8, "SDA", "3 SDA"), (5, 8, "SCL", "4 SCL")],
    "J2 ความชื้น (XH 3P)": [(6, 8, "GND", "1 GND"), (7, 8, "3V3S", "2 VCC"), (8, 8, "MOIST", "3 AOUT")],
    "J3 DS18B20 (XH 3P)": [(6, 1, "GND", "1 GND ดำ"), (7, 1, "3V3S", "2 VCC แดง"), (8, 1, "DQ", "3 DATA เหลือง")],
    "Q1 AO3401 (บอร์ดแปลง G-S-D)": [(2, 3, "GATE", "G"), (3, 3, "3V3", "S"), (4, 3, "3V3S", "D")],
    "R1 1M": [(1, 6, "VBAT", "a"), (4, 6, "ADC_BAT", "b")],
    "R2 1M": [(5, 6, "ADC_BAT", "a"), (8, 6, "GND", "b")],
    "R5 100k (ดึงปุ่มขึ้น)": [(1, 5, "3V3", "a"), (4, 5, "BTN", "b")],
    "C1 100nF": [(5, 5, "ADC_BAT", "a"), (6, 5, "GND", "b")],
    "C2 10µF (ไฟเซนเซอร์)": [(7, 5, "3V3S", "+"), (8, 5, "GND", "−")],
    "R3 100k (ดึง gate ขึ้น)": [(1, 4, "3V3", "a"), (4, 4, "GATE", "b")],
    "R4 1k (gate)": [(5, 4, "GATE", "a"), (8, 4, "GATE_MCU", "b")],
    "C3 100nF (ไฟเซนเซอร์)": [(6, 3, "3V3S", "a"), (7, 3, "GND", "b")],
    "R6 4.7k (ดึง DQ ขึ้น)": [(9, 3, "3V3S", "a"), (9, 6, "DQ", "b")],
    "W ปุ่ม (สาย 2 เส้น)": [(9, 8, "BTN", "ปุ่ม 1"), (9, 7, "GND", "ปุ่ม 2")],
    "W BMS P+ / P−": [(1, 1, "VBAT", "P+"), (1, 2, "GND", "P−")],
}
# D10 ต่อผ่าน R4: net GATE_MCU = XIAO D10
for i, (c, r, n, p) in enumerate(PARTS["XIAO"]):
    if p == "D10":
        PARTS["XIAO"][i] = (c, r, "GATE_MCU", p)
# สายใต้บอร์ด/บนบอร์ดนอกแผ่น (ไม่ใช้รู)
OFFBOARD = [("XIAO BAT+ (แผ่นใต้บอร์ด)", "VBAT"), ("XIAO BAT− (แผ่นใต้บอร์ด)", "GND"),
            ("BMS B+ ← รางถ่าน +", "CELL+"), ("BMS B− ← รางถ่าน −", "CELL−")]

# ---------- ตรวจ ----------
errs = []
holes = {}
for part, pins in PARTS.items():
    for c, r, n, p in pins:
        if not (1 <= c <= 16 and 1 <= r <= 8):
            errs.append(f"{part}.{p} อยู่นอกบอร์ด ({c},{r})")
        if (c, r) in holes:
            errs.append(f"รูซ้ำ ({c},{r}): {holes[(c, r)]} กับ {part}.{p}")
        holes[(c, r)] = f"{part}.{p}"
nets = {}
for part, pins in PARTS.items():
    for c, r, n, p in pins:
        if n:
            nets.setdefault(n, []).append((c, r, part, p))
for n, h in nets.items():
    if len(h) < 2 and n not in ("VBAT",):
        errs.append(f"net {n} มีจุดเดียว: {h}")
# ตรวจเทียบเฟิร์มแวร์
cfg = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else ""
GPIO_OF = {"D0": 0, "D1": 1, "D2": 2, "D3": 21, "D4": 22, "D5": 23, "D10": 18}       # จาก pins_arduino.h ของ XIAO_ESP32C6
want = {"PIN_BAT": "ADC_BAT", "PIN_MOIST": "MOIST", "PIN_BTN": "BTN", "PIN_1WIRE": "DQ", "PIN_SDA": "SDA", "PIN_SCL": "SCL",
        "PIN_SENS_EN": "GATE_MCU"}
for name, net in want.items():
    m = re.search(rf"#define {name}\s+(\d+)", cfg)
    if not m:
        errs.append(f"ไม่พบ {name} ใน config.h"); continue
    gpio = int(m.group(1))
    xpin = [p for (c, r, n, p) in PARTS["XIAO"] if n == net]
    if not xpin or GPIO_OF.get(xpin[0]) != gpio:
        errs.append(f"{name}=GPIO{gpio} แต่บอร์ดต่อ net {net} ที่ {xpin}")
# กฎไฟฟ้า
def legs(part): return {p: n for (c, r, n, p) in PARTS[part]}
q = legs("Q1 AO3401 (บอร์ดแปลง G-S-D)")
if not (q["S"] == "3V3" and q["D"] == "3V3S" and q["G"] == "GATE"): errs.append("AO3401 ต่อผิดทิศ (S ต้อง 3V3, D ต้อง ไฟเซนเซอร์)")
if set(legs("R3 100k (ดึง gate ขึ้น)").values()) != {"3V3", "GATE"}: errs.append("R3 ต้องต่อ gate ↔ 3V3 (ดับตอนหลับ)")
if set(legs("R6 4.7k (ดึง DQ ขึ้น)").values()) != {"3V3S", "DQ"}: errs.append("R6 ต้องดึงขึ้นไปไฟเซนเซอร์ (ไม่จ่ายย้อนตอนดับ)")
for j in ("J1 I2C (XH 4P)", "J2 ความชื้น (XH 3P)", "J3 DS18B20 (XH 3P)"):
    if "3V3" in legs(j).values(): errs.append(f"{j} ต่อ 3V3 ตรง → เซนเซอร์ไม่ดับตอนหลับ")
if set(legs("R1 1M").values()) != {"VBAT", "ADC_BAT"} or set(legs("R2 1M").values()) != {"ADC_BAT", "GND"}: errs.append("ตัวแบ่งแบตผิด")
# ตัวชิ้นทับรู: รูระหว่างขาของชิ้น 2 ขา (ตัว R/C นอนทับ) + ตัว JST/บอร์ดแปลง
reserved = {}
for part, pins in PARTS.items():
    if part == "XIAO" or part.startswith("W ") or len(pins) != 2: continue
    (c1, r1, _, _), (c2, r2, _, _) = pins
    if r1 == r2:
        for c in range(min(c1, c2) + 1, max(c1, c2)): reserved[(c, r1)] = part
    elif c1 == c2:
        for r in range(min(r1, r2) + 1, max(r1, r2)): reserved[(c1, r)] = part
for c in range(2, 6): reserved[(c, 7)] = "J1 (ตัว)"
for c in range(6, 9): reserved[(c, 7)] = "J2 (ตัว)"
for c in range(6, 9): reserved[(c, 2)] = "J3 (ตัว)"
for c in range(2, 5):
    for r in (1, 2): reserved[(c, r)] = "Q1 (บอร์ดแปลง)"
for k, who in reserved.items():
    if k in holes: errs.append(f"{holes[k]} อยู่ใต้ตัว {who} ที่ {k}")
# รูใต้ XIAO (นอกจากขา XIAO) ห้ามมีชิ้น (ขา header สูง 2.5 มม.)
for (c, r), who in holes.items():
    if 10 <= c <= 16 and 2 < r < 8 and not who.startswith("XIAO"): errs.append(f"{who} อยู่ใต้ XIAO")

# ---------- เส้นต่อใต้บอร์ด: ต่อรูใน net เดียวกันด้วย MST (สั้นสุด) ----------
wires = []
for n, h in nets.items():
    pts = [(c, r) for c, r, _, _ in h]
    done = [pts[0]]; rest = pts[1:]
    while rest:
        best = min(((a, b) for a in done for b in rest), key=lambda e: abs(e[0][0] - e[1][0]) + abs(e[0][1] - e[1][1]))
        wires.append((n, best[0], best[1])); done.append(best[1]); rest.remove(best[1])

COL = {"GND": (0.1, 0.1, 0.1), "3V3": (0.85, 0.1, 0.1), "3V3S": (0.95, 0.45, 0.0), "VBAT": (0.75, 0.0, 0.5),
       "ADC_BAT": (0.5, 0.3, 0.8), "GATE": (0.2, 0.6, 0.2), "GATE_MCU": (0.1, 0.45, 0.1), "SDA": (0.1, 0.4, 0.9),
       "SCL": (0.0, 0.7, 0.8), "MOIST": (0.6, 0.45, 0.1), "DQ": (0.9, 0.75, 0.0), "BTN": (0.95, 0.4, 0.7)}


def draw(path, title, underside=False):
    S = 46; W, H = 16 * S + 340, 8 * S + 150
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); cx = cairo.Context(surf)
    cx.set_source_rgb(1, 1, 1); cx.paint()
    cx.select_font_face("Loma"); cx.set_font_size(15)
    ox, oy = 40, 60
    def P(c, r):
        cc = (17 - c) if underside else c
        return ox + (cc - 0.5) * S, oy + (8.5 - r) * S
    cx.set_source_rgb(0.80, 0.70, 0.45); cx.rectangle(ox, oy, 16 * S, 8 * S); cx.fill()
    cx.set_source_rgb(0, 0, 0); cx.move_to(ox, 30); cx.show_text(title)
    # กรอบ XIAO / ชิ้น (ด้านบนเท่านั้น)
    if not underside:
        x0, y0 = P(10, 8.5); x1, y1 = P(17.0, 1.5)
        cx.set_source_rgba(0.15, 0.15, 0.15, 0.25); cx.rectangle(x0 - S * 0.5, y0, x1 - x0, y1 - y0); cx.fill()
        cx.set_source_rgb(0, 0, 0); cx.move_to(*P(10.4, 6.6)); cx.show_text("XIAO ESP32C6 (บนขา header)")
        cx.move_to(*P(14.6, 3.6)); cx.show_text("ทาง USB-C")
    # เส้นต่อ
    if underside:
        for n, a, b in wires:
            cx.set_source_rgb(*COL.get(n, (0.3, 0.3, 0.3))); cx.set_line_width(5)
            (xa, ya), (xb, yb) = P(*a), P(*b)
            mx, my = (xa + xb) / 2, (ya + yb) / 2 - 0.12 * abs(xa - xb)      # โค้งเล็กน้อย = สายหุ้มฉนวนจุดต่อจุด
            cx.move_to(xa, ya); cx.curve_to(mx, my, mx, my, xb, yb); cx.stroke()
    # รู
    for c in range(1, 17):
        for r in range(1, 9):
            x, y = P(c, r); cx.set_source_rgb(0.55, 0.45, 0.25); cx.arc(x, y, 6, 0, 2 * math.pi); cx.fill()
    # ขาชิ้น
    for part, pins in PARTS.items():
        for c, r, n, p in pins:
            x, y = P(c, r)
            cx.set_source_rgb(*COL.get(n, (0.6, 0.6, 0.6))); cx.arc(x, y, 9, 0, 2 * math.pi); cx.fill()
            cx.set_source_rgb(1, 1, 1); cx.set_font_size(9)
            lab = p if part == "XIAO" else part.split()[0]
            te = cx.text_extents(lab); cx.move_to(x - te[2] / 2, y + 3); cx.show_text(lab); cx.set_font_size(15)
        if not underside and part != "XIAO" and len(pins) >= 2:
            (xa, ya), (xb, yb) = P(pins[0][0], pins[0][1]), P(pins[-1][0], pins[-1][1])
            cx.set_source_rgba(0, 0, 0, 0.35); cx.set_line_width(3); cx.move_to(xa, ya); cx.line_to(xb, yb); cx.stroke()
    # ป้ายแกน
    cx.set_source_rgb(0, 0, 0); cx.set_font_size(12)
    for c in range(1, 17):
        x, _ = P(c, 1); cx.move_to(x - 5, oy + 8 * S + 18); cx.show_text(str(c))
    for r in range(1, 9):
        _, y = P(1, r); cx.move_to(ox - 22 if not underside else ox + 16 * S + 6, y + 4); cx.show_text(str(r))
    # คำอธิบายสี
    lx = ox + 16 * S + 40; ly = oy
    cx.set_font_size(13)
    for n, c in COL.items():
        cx.set_source_rgb(*c); cx.rectangle(lx, ly, 18, 12); cx.fill()
        cx.set_source_rgb(0, 0, 0); cx.move_to(lx + 26, ly + 11); cx.show_text(n); ly += 22
    surf.write_to_png(path)


if __name__ == "__main__":
    out = sys.argv[2] if len(sys.argv) > 2 else "."
    draw(f"{out}/แผ่นปริ้นต์_ด้านบน.png", "ด้านบน (วางชิ้น) — คอลัมน์ 1–16 ซ้ายไปขวา, แถว 1–8 ล่างขึ้นบน, USB-C ชี้ขวา")
    draw(f"{out}/แผ่นปริ้นต์_ด้านล่าง.png", "ด้านล่าง: สายหุ้มฉนวนจุดต่อจุด (ภาพกลับซ้ายขวา = ตรงกับที่เห็นตอนพลิกบอร์ด)", underside=True)
    rep = {"errors": errs, "nets": {n: [f"{p}@({c},{r}) {pp}" for c, r, p, pp in h] for n, h in nets.items()},
           "wires": [f"{n}: ({a[0]},{a[1]}) → ({b[0]},{b[1]})" for n, a, b in wires], "offboard": OFFBOARD}
    json.dump(rep, open(f"{out}/perfboard_check.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("ERRORS:", errs or "ไม่มี"); print(len(wires), "เส้น")
