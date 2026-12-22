# ค่าพิกัดร่วมของเครื่องวัด LUX — ใช้ทั้ง make_lux.py (CAD) และ render_lux.py (Blender)
# เก็บเป็น Python ล้วน (ไม่ใช้ manifold3d) เพื่อให้ Blender รันได้ · แก้ค่าที่นี่ที่เดียว
# หน่วย: มม. · แกน X = แกนแคปซูล (หน้า USB-C ที่ X=0)
R = 15.0            # รัศมีตัวถังภายนอก (Ø30)
BORE = 13.0         # รัศมีโพรงเกลียวใน
ZB = -5.08          # ผิวบนแผ่นปริ้นต์ 13×7
X_XIAO0 = 2.7       # ขอบหน้า XIAO
X_COL1 = 5.63       # X ของคอลัมน์ 1 บนแผ่นปริ้นต์
PITCH = 2.54
CELL_D = 18.6       # INR18650 ซองใหญ่สุด
CELL_LEN = 65.5
BULK0, BULK1 = 38.0, 39.6   # ผนังกั้นท้าย sled
TAB = 0.4
SPRING = 2.0
CUP_FLOOR = 1.6
HEAD_LEN = 9.0      # ความยาวหัวฝา (ชิ้นเกลียว)
SLEEVE_R = 12.5     # ปลอกถ่าน/sled: ต้องเล็กกว่าเกลียวใน min (BORE-0.15 = 12.85) อย่างน้อย 0.2

CELL0 = BULK1 + TAB
CELL1 = CELL0 + CELL_LEN
X_REAR = CELL1 + SPRING + CUP_FLOOR     # ท้ายฝา (ไม่รวมขอบ +0.4)
LB = X_REAR - HEAD_LEN                  # ท้ายตัวถัง

def XC(c):
    """X ของคอลัมน์ c (1..13) บนแผ่นปริ้นต์"""
    return X_COL1 + PITCH * (c - 1)
