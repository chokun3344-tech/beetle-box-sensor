# ตัวขับการจำลองเครื่องวัดกล่องด้วง: รันเฟิร์มแวร์จริงทีละบูต (deep sleep = จบ process) + แบต + สภาพแวดล้อม + Apps Script จริง
import json, math, os, random, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "build", "boxsim")
GS = os.path.join(HERE, "..", "server", "apps_script.gs")
SECRET = "คำลับเดียวกับใน Apps Script"            # ค่าใน secrets.example.h
OCV = [(0, 2.90), (2, 3.10), (5, 3.30), (10, 3.42), (20, 3.53), (30, 3.60), (40, 3.65), (50, 3.71), (60, 3.78),
       (70, 3.86), (80, 3.95), (90, 4.05), (100, 4.18)]
EPOCH = 1797292800                              # เวลาเสมือน→epoch จริง (NTP ซิม); ฝั่ง Apps Script ใช้ epoch เหมือนกัน
SLEEP_mA = 0.015 + 0.0021 + 0.003 + 0.0005    # XIAO C6 deep sleep (Seeed 15 µA) + ตัวแบ่ง 1M/1M + BMS DW01 ~3 µA + รั่ว FET


def ocv(soc):
    soc = max(0, min(100, soc))
    for (a, va), (b, vb) in zip(OCV, OCV[1:]):
        if soc <= b:
            return va + (vb - va) * (soc - a) / (b - a)
    return OCV[-1][1]


class Run:
    def __init__(self, name, days, cap_mAh=3500, soc0=100, env=None, ev=None, start_hour=0, rtc_drift=0.0, seed=1, server_secret=None, **dev):
        self.name, self.days, self.cap, self.soc0 = name, days, cap_mAh, soc0
        self.env = env or (lambda t: {})
        self.ev = ev or {}
        self.dev = dev
        self.start_hour = start_hour
        self.drift = rtc_drift
        self.seed = seed
        self.server_secret = server_secret or SECRET
        self.dir = os.path.join("/tmp/boxsim", name)
        shutil.rmtree(self.dir, ignore_errors=True); os.makedirs(self.dir)

    def base_env(self, t):
        h = (t / 3600 + self.start_hour) % 24
        air = 24.5 + 1.2 * math.sin((h - 9) / 24 * 2 * math.pi)       # ห้องแอร์กลางคืน ~23–26
        e = dict(airT=air, rh=86 + 4 * math.sin(h / 24 * 2 * math.pi), matT=air + 0.4, matT2=air + 0.6, moist=0.55, lux=2, co2=700)
        e.update(self.env(t))
        return e

    def run(self):
        t_true = 0.0; t_dev = 0.0; wake = 0; used = 0.0; boots = []; posts = []; epoch_ok = False
        end = self.days * 86400
        serial = self.ev.get("serial", [])
        buttons = sorted(self.ev.get("buttons", []))
        dead = False
        while t_true < end:
            e = self.base_env(t_true)
            ev = {k: f(t_true) for k, f in self.ev.get("dyn", {}).items()}
            soc = self.soc0 - used / self.cap * 100 - (t_true / 86400 / 30) * 2.0      # + self-discharge 2%/เดือน
            inp = dict(t0_us=t_dev * 1e6, epoch_ok=int(epoch_ok), wake=wake, vocv=ocv(soc), seed=self.seed + len(boots), **e, **self.dev, **ev)
            with open(os.path.join(self.dir, "in.txt"), "w") as f:
                f.write("".join(f"{k}={float(v)}\n" for k, v in inp.items()))
            with open(os.path.join(self.dir, "serial.txt"), "w") as f:
                f.write("".join(f"{ms} {cmd}\n" for ms, cmd in serial) if wake == 0 and not boots else "")
            pp = os.path.join(self.dir, "posts.jsonl")
            if os.path.exists(pp): os.remove(pp)
            subprocess.run([BIN, self.dir], check=True, timeout=60)
            out = {}
            for l in open(os.path.join(self.dir, "out.txt")):
                k, v = l.rstrip("\n").split("=", 1); out[k] = v
            awake = float(out["awake_us"]) / 1e6
            if os.path.exists(pp):
                for l in open(pp):
                    p = json.loads(l)
                    tp = t_true + (p["t_us"] / 1e6 - t_dev)
                    posts.append(dict(t_ms=int((tp + EPOCH) * 1000), note=p["note"], body=p["body"]))
            boots.append(dict(t=t_true, wake=wake, awake=awake, mAs=float(out["mAs"]), soc=soc, vmin=float(out["vmin"]),
                              flags={k[5:]: v for k, v in out.items() if k.startswith("flag_")}, brown=int(out["brownout"]),
                              meas=(wake != 0 or True), env=e))
            used += float(out["mAs"]) / 3600
            if out.get("ntp") == "1": epoch_ok = True      # ซิงก์ NTP แล้ว RTC จำเวลาจริงข้าม deep sleep
            t_true += awake; t_dev += awake
            if int(out["brownout"]):
                wake = 0; t_true += 0.2; t_dev = 0.0; epoch_ok = False; continue          # รีเซ็ตไฟตก: RTC หาย เวลาเริ่ม 0
            sl = float(out["sleep_us"]) / 1e6
            nb = next((b for b in buttons if b > t_true), None)
            cand = []
            if sl > 0: cand.append((t_true + sl / (1 + self.drift), 1, sl))
            if int(out["ext1"]) and nb is not None: cand.append((nb, 2, None))
            if not cand:
                dead = True; break
            tw, wake, _ = min(cand)
            dt = tw - t_true
            used += SLEEP_mA * dt / 3600
            t_true = tw; t_dev += dt * (1 + self.drift)
            if wake == 2: buttons.remove(nb)
        self.boots, self.posts, self.used, self.dead, self.t_end = boots, posts, used, dead, t_true
        with open(os.path.join(self.dir, "posts_true.jsonl"), "w") as f:
            for p in posts: f.write(json.dumps(p, ensure_ascii=False) + "\n")
        r = subprocess.run(["node", os.path.join(HERE, "sheet_harness.js"), GS, os.path.join(self.dir, "posts_true.jsonl"),
                            self.server_secret, os.path.join(self.dir, "sheet.json")], capture_output=True, text=True)
        if r.returncode: raise RuntimeError(r.stderr)
        sh = json.load(open(os.path.join(self.dir, "sheet.json")))
        self.rows, self.replies = sh["rows"], sh["replies"]
        return self

    # ---------- สรุป ----------
    def summary(self):
        days = self.t_end / 86400
        flags = {}
        for b in self.boots:
            for k, v in b["flags"].items():
                if k in ("nvs_writes", "led_on_events"): continue
                flags[k] = flags.get(k, 0) + 1
        nvs_timer = sum(int(b["flags"].get("nvs_writes", 0)) for b in self.boots if b["wake"] == 1)
        meas = [b for b in self.boots if not b["brown"]]
        return dict(name=self.name, days=round(days, 2), boots=len(self.boots), rows=len(self.rows), posts=len(self.posts),
                    mAh_per_day=round(self.used / max(days, 1e-9), 2), soc_end=round(self.boots[-1]["soc"], 1),
                    awake_s_per_day=round(sum(b["awake"] for b in self.boots) / max(days, 1e-9), 1),
                    vmin=round(min(b["vmin"] for b in self.boots), 3), brownouts=sum(b["brown"] for b in self.boots),
                    dead=self.dead, flags=flags, nvs_writes_on_timer_wakes=nvs_timer,
                    replies=sorted(set(self.replies)))
