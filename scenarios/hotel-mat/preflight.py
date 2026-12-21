"""Run inside the stationary guard container; reads ROS and fixture evidence only."""
import json
import math
import os
from pathlib import Path
import sys
import time

import rclpy
from nav2_msgs.srv import GetCostmap

sys.path.insert(0, '/opt/semantic-safety/src')
from phase6_semantic_checks import normalize_grid, semantic_costs_at_target

shared = Path('/tmp/phase5-sam3-shared')
out = Path('/tmp/phase5-native-results')
mat = json.loads((shared/'ground-truth.json').read_text())['mat']
spawn = json.loads((out/'assets/map-audit.json').read_text())['initial_model_pose']
rclpy.init(args=[])
node = rclpy.create_node('mat_stationary_preflight')
client = node.create_client(GetCostmap, '/robot_1/global_costmap/get_semantic_layer')
if not client.wait_for_service(timeout_sec=8):
    raise SystemExit('global semantic grid unavailable')
# The costmap's semantic layer needs ~60-90 s of streaming after the
# perception upgrade before it holds cells, and the worker's leases must all
# be populated. Poll patiently: the acceptance conditions are unchanged;
# only the observation window was too short for a fast bring-up. The
# verifier's PHASE5_FIXTURE_TIMEOUT_S budget was raised to 1500 s in step.
deadline = time.monotonic()+120
while time.monotonic()<deadline:
    future = client.call_async(GetCostmap.Request())
    rclpy.spin_until_future_complete(node, future, timeout_sec=3)
    if not future.done(): raise SystemExit('grid request timed out')
    cells = semantic_costs_at_target(normalize_grid(future.result().map), None, mat, target_cost=254)
    gate = json.loads((out/'operator-ready.json').read_text())
    native = gate['native']; physical = native['physical']
    worker = json.loads((shared/'status.json').read_text())
    now = time.time_ns()
    ages = {k:(now-v['wall_ns'])/1e6 if v else None for k,v in worker['leases'].items()}
    stopped = (gate['phase']=='waiting_for_operator' and gate['token']==os.environ['PHASE5_OPERATOR_DEMO_TOKEN']
               and native['armed'] is False and native['pending'] is False and native['applied_vx']==native['applied_wz']==0
               and physical['velocity_valid'] and 0<=physical['speed']<0.005 and 0<=physical['angular_speed']<0.02
               and math.hypot(physical['x']-spawn[0],physical['y']-spawn[1])<0.02
               and 0 <= now - gate['written_wall_ns'] < 500_000_000 and 0 <= now - physical['wall_ns'] < 500_000_000)
    camera = worker['camera']
    ok = (stopped and cells['passed'] and worker['ready'] and worker['result_streak_s']>=1.0 and camera['count']>=5
          and camera['input_transport']=='gz' and not camera['rollback'] and all(a is not None and 0<=a<500 for a in ages.values()))
    result = dict(passed=bool(ok), waiting_at_spawn=bool(stopped), physical=physical, camera=camera, capture_ages_ms=ages,
                  global_mat_cells=cells['global_soft_cells_inside_target'], mat=mat, result_streak_s=worker['result_streak_s'])
    if ok: break
    time.sleep(.2)
node.destroy_node(); rclpy.shutdown()
print(json.dumps(result))
raise SystemExit(0 if ok else 1)
