import json, sys
sys.path.insert(0, '.')
from run_sim import Run
r = Run("smoke", 1, ev=dict(serial=[(2000, "id T02"), (3000, "cal air"), (4000, "status"), (5000, "sleep")])).run()
print(json.dumps(r.summary(), ensure_ascii=False, indent=1))
print(r.rows[:3]); print(len(r.rows))
print(open('/tmp/boxsim/smoke/serial.log').read()[:1500])
