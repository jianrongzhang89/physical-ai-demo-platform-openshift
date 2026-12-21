"""Operate a Helm-owned, single-Pod Gazebo hotel simulation."""
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

import yaml


ACTIONS = {"up": "install an idle simulator", "status": "show workload readiness and image IDs",
           "preflight": "check the stationary scene and planned clearance", "run": "dispatch the monitored simulated patrol",
           "collect": "recover and audit the saved patrol result", "down": "uninstall this patrol"}
TRIAL = "source /opt/ros/jazzy/setup.bash && source /opt/rmf_demos_ws/install/setup.bash && exec python3 /opt/ros2-demo/scripts/phase8_multilevel_trial.py"


def check_capture_source(graph):
    publishers = graph.partition('Subscription count:')[0].splitlines()
    if ('Publisher count: 1' not in publishers or
            [line for line in publishers if line.startswith('Node name:')] != ['Node name: phase8_rgbd_camera_bridge']):
        raise ValueError('expected Gazebo RGB-D bridge as the sole capture trace publisher')


def manage(args, rendered, root):
    oc = ["oc", "-n", args.namespace]
    release = Path(args.release)
    deploy, = [d for d in yaml.safe_load_all(rendered) if d and d['kind'] == 'Deployment']
    name = deploy['metadata']['name']
    if args.command == 'up':
        subprocess.run(oc + ['create', '--dry-run=server', '-f', '-'], input=rendered, text=True, check=True)
        with TemporaryDirectory() as tmp:
            charts = Path(tmp) / 'charts'
            shutil.copytree(root/'charts', charts, ignore=shutil.ignore_patterns('charts'))
            chart = str(charts/'hotel-patrol')
            subprocess.run(['helm', 'dependency', 'build', chart, '--skip-refresh'], check=True)
            subprocess.run(['helm', 'install', args.name, chart, '-n', args.namespace,
                            '-f', str(release/'hotel-patrol.yaml'), '-f', str(Path(args.site)/'hotel-patrol.yaml'),
                            '--set-file', 'identityJSON='+str(release/'serving-identity.json')], check=True)
        return
    live = json.loads(subprocess.check_output(oc + ['get','deployment',name,'-o','json']))
    if live['metadata'].get('annotations', {}).get('meta.helm.sh/release-name') != args.name:
        raise ValueError('unexpected deployment owner')
    if args.command == 'down':
        subprocess.run(['helm','uninstall',args.name,'-n',args.namespace,'--wait'],check=True)
        return
    selector = ','.join(k+'='+v for k,v in deploy['spec']['selector']['matchLabels'].items())
    pods = json.loads(subprocess.check_output(oc+['get','pods','-l',selector,'-o','json']))['items']
    pods = [p for p in pods if not p['metadata'].get('deletionTimestamp')]
    if len(pods) != 1:
        raise ValueError(f'expected one current hotel pod, found {len(pods)}')
    pod = pods[0]; pod_name = pod['metadata']['name']
    if args.command in ('preflight','run'):
        # Wait for both readiness probes on the same Pod; rollout readiness can
        # change between commands while camera and inference warm up.
        subprocess.run(oc+['wait','--for=condition=Ready','pod/'+pod_name,'--timeout=120s'],check=True)
        current = json.loads(subprocess.check_output(oc+['get','pod',pod_name,'-o','json']))
        if current['metadata']['uid'] != pod['metadata']['uid']:
            raise ValueError('hotel pod changed during readiness check')
        pod = current
    states = pod['status'].get('containerStatuses', [])
    info = {'namespace':args.namespace, 'release':args.name, 'pod':pod_name, 'uid':pod['metadata']['uid'],
            'phase':pod['status']['phase'], 'containers':{s['name']:{k:s.get(k) for k in
            ('ready','imageID','restartCount','state')} for s in states}}
    if args.command == 'status':
        print(json.dumps(info,indent=2)); return
    expected = {c['name']: c['image'].split('@')[1] for c in deploy['spec']['template']['spec']['containers']}
    if {s['name']:s.get('imageID','').split('@')[-1] for s in states} != expected:
        raise ValueError('running image IDs do not match both release pins')
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    (out/'pod.json').write_text(json.dumps(info,indent=2)+'\n')
    (out/'rendered.yaml').write_text(rendered)
    evidence = {'collected_at': datetime.now(timezone.utc).isoformat(),
                'rendered_sha256': hashlib.sha256(rendered.encode()).hexdigest(),
                'auditor_sha256': hashlib.sha256((root/'scenarios/hotel-patrol/audit.py').read_bytes()).hexdigest()}
    for f in ('images.yaml','serving-identity.json'):
        shutil.copyfile(release/f, out/f)
    if (release/'provenance.json').is_file():
        shutil.copyfile(release/'provenance.json', out/'build-provenance.json')
    execute = oc+['exec',pod_name,'-c','hotel-nav2-rmf','--']
    basename = 'preflight' if args.command=='preflight' else 'patrol'
    remote = '/tmp/demo-patrol.json' if basename == 'patrol' else '/tmp/demo-preflight-'+uuid4().hex+'.json'
    if args.command != 'collect':
        if not all(s['ready'] for s in states):
            raise ValueError('both containers must be ready')
        graph = subprocess.check_output(execute+['bash','-c', 'source /opt/ros/jazzy/setup.bash && ros2 topic info /robot_1/camera/capture_trace -v'],text=True)
        (out/'capture-publishers.txt').write_text(graph)
        check_capture_source(graph)
        snapshot = subprocess.check_output(execute+['cat','/phase8-status/semantic-status.json'])
        (out/'adapter-start.json').write_bytes(snapshot)
        expected_identity = json.loads((release/'serving-identity.json').read_bytes())
        if json.loads(snapshot).get('deployment_identity') != expected_identity:
            raise ValueError('running adapter is not bound to the expected serving identity')
        # One dispatch per pod; retain failed runs for independent review.
        if args.command=='run':
            subprocess.run(execute+['mkdir','/tmp/demo-dispatch-lock'],check=True)
        action = '--dispatch' if args.command=='run' else '--preflight-only'
        with (out/'trial.log').open('wb') as log:
            trial = subprocess.run(execute+['bash','-c',TRIAL+' '+action+' --output '+remote],stdout=log,stderr=subprocess.STDOUT)
        if trial.returncode:
            print(f'trial failed; see {out}/trial.log',file=sys.stderr)
    for container in expected:
        with (out/(container+'.log')).open('wb') as log:
            subprocess.run(oc+['logs',pod_name,'-c',container,'--timestamps','--tail=2500'],stdout=log,stderr=subprocess.STDOUT)
    result = subprocess.check_output(execute+['cat',remote]); data=json.loads(result)
    (out/(basename+'.json')).write_bytes(result)
    evidence.update(result_sha256=hashlib.sha256(result).hexdigest(),task_id=data.get('task_id'))
    (out/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    if args.command=='preflight':
        if data.get('status')!='PASS' or data.get('motion_dispatched') is not False:
            raise ValueError('stationary preflight failed: '+str(data.get('reason')))
        trial.check_returncode(); print(json.dumps(data)); return
    audit = subprocess.run([sys.executable, str(root/'scenarios/hotel-patrol/audit.py'),str(out/'patrol.json')],capture_output=True)
    (out/'audit.json').write_bytes(audit.stdout)
    print(audit.stdout.decode()); audit.check_returncode()
    if args.command=='run':
        trial.check_returncode()
