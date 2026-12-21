"""Run inside a Phase 3 CPU adapter pod with its normal mTLS environment.

Usage: python3 mat-serving-sample.py frame.jpg. Uses a static image, never ROS.
Measure ten sequential requests and difference the server's own counters.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import urllib.request
import uuid

from PIL import Image
from http_backend import HttpSam3Backend
from inference_contract import make_request


def main(path):
    env = os.environ
    url = env['SEMANTIC_ENDPOINT']
    identity = json.loads(Path(env['SEMANTIC_DEPLOYMENT_IDENTITY']).read_text())
    client = HttpSam3Backend(url, env['SEMANTIC_TLS_CA'], env['SEMANTIC_TLS_CERT'],
                             env['SEMANTIC_TLS_KEY'], identity)
    client.initialize()

    def metrics():
        with urllib.request.urlopen(url+'/metrics', context=client.context, timeout=3) as response:
            return {key: float(value) for key, value in (line.split() for line in
                    response.read().decode().splitlines() if line and not line.startswith('#'))}

    frame = Image.open(path).convert('RGB')
    if frame.size != (640, 480):
        raise ValueError('expected a 640x480 qualification frame')
    epoch = str(uuid.uuid4())
    before = metrics()
    time.sleep(1)
    start = metrics()
    if start['semantic_worker_busy'] or start['semantic_worker_duration_seconds_count'] != before['semantic_worker_duration_seconds_count']:
        raise RuntimeError('shared model is in use; sample deferred')
    times = []
    try:
        for i in range(10):
            request = make_request(frame, sequence=i+1, epoch=epoch, generation=1,
                stamp=time.time_ns(), frame='camera_color_optical_frame', prompt='red mat',
                threshold=identity['threshold'], budget_ms=500)
            tick = time.monotonic_ns()
            result = client.predict(request)
            times.append((time.monotonic_ns()-tick)/1e6)
            if result['status'] != 'ok':
                raise RuntimeError('model sample failed: '+result['status'])
        end = metrics()
    finally:
        client.close()
    counts, means = {}, {}
    for stage in ('admission','queue','backend','worker'):
        metric = 'semantic_'+stage+'_duration_seconds_'
        counts[stage] = end[metric+'count']-start[metric+'count']
        if counts[stage] != len(times):
            raise RuntimeError('unexpected request count; discard concurrent sample')
        means[stage] = 1000*(end[metric+'sum']-start[metric+'sum'])/counts[stage]
    print(json.dumps({'image_sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        'serving_image_digest':identity['container_digest'], 'client_roundtrip_ms':times,
        'client_mean_ms':sum(times)/len(times),'server_counts':counts,'server_mean_ms':means}, indent=2))


if __name__ == '__main__':
    main(sys.argv[1])
