import json
from pathlib import Path
import sys
import unittest

import yaml
import test_platform
from test_platform import ROOT

sys.path.insert(0, str(ROOT / 'tools'))
import builds
import patrol


class HotelPatrol(unittest.TestCase):
    setUp = test_platform.Platform.setUp
    demo = test_platform.Platform.demo

    def test_release_isolation_and_identity(self):
        images = {n: 'registry.example.org/demo/'+n+'@sha256:'+str(i)*64 for i,n in enumerate(builds.TARGETS, 1)}
        builds.write_release(self.tmp, images)
        selectors = []
        for namespace, name in [('project-a','morning'),('project-b','evening')]:
            text = self.demo('render','hotel-patrol','--namespace',namespace,'--name',name,'--release',self.tmp)
            resources = {d['kind']:d for d in yaml.safe_load_all(text) if d}
            self.assertNotIn('Route', resources)
            self.assertNotIn('Secret', resources)
            self.assertEqual(resources['NetworkPolicy']['spec']['ingress'], [])
            spec = resources['Deployment']['spec']['template']['spec']
            self.assertFalse(spec['automountServiceAccountToken'])
            hotel, adapter = spec['containers']
            self.assertEqual([hotel['image'],adapter['image']], [images['hotel-patrol'], images['sam3-adapter']])
            self.assertNotIn('tls',[v['name'] for v in hotel['volumeMounts']]); self.assertIn('tls',[v['name'] for v in adapter['volumeMounts']])
            self.assertNotIn('--dispatch', text)
            selectors.append(resources['Service']['spec']['selector'])
            self.assertEqual(selectors[-1],resources['Deployment']['spec']['selector']['matchLabels'])
            cfg = resources['ConfigMap']['data']
            self.assertEqual(json.loads(cfg['identity.json']),builds.identity(images['sam3-server']))
            self.assertIn('name="lo"', cfg['cyclonedds.xml'])
        self.assertNotEqual(*selectors)
        Path(self.tmp/'serving-identity.json').write_text('{}')
        self.demo('render','hotel-patrol','--namespace','demo','--name','tour','--release',self.tmp,error='identity mismatch')

    def test_reject_capture_proxy_or_mixed_authority(self):
        bridge = 'Node name: phase8_rgbd_camera_bridge'
        proxy = 'Node name: semantic_camera_compressor'
        patrol.check_capture_source('Publisher count: 1\n'+bridge+'\nSubscription count: 1\nNode name: client')
        for graph in ['Publisher count: 1\n'+proxy, 'Publisher count: 2\n'+bridge+'\n'+proxy]:
            with self.assertRaisesRegex(ValueError,'sole capture trace publisher'):
                patrol.check_capture_source(graph)
