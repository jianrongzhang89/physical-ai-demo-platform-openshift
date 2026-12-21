"""Exercise the real bridges with inert ROS strings on the mat timing channels."""
import collections
import json
import sys
import time

CAMERA = '/robot_1/camera/compression_trace'
TIMING = '/robot_1/semantic/timing'
STATUS = '/robot_1/semantic/status'
PRIVATE = '/phase4_qualification/unlisted'
PUBS = {'fixture': (CAMERA, PRIVATE), 'perception': (TIMING, STATUS), 'navigation': ()}
SUBS = {'fixture': (TIMING, STATUS), 'perception': (CAMERA, PRIVATE), 'navigation': (TIMING, STATUS, CAMERA, PRIVATE)}
EXPECTED = {'fixture': (TIMING, STATUS), 'perception': (CAMERA,), 'navigation': (TIMING,)}


def main(role, run, release):
    import rclpy
    from std_msgs.msg import String

    rclpy.init(args=[])
    node = rclpy.create_node('transport_qualification')
    pubs = {t: node.create_publisher(String, t, 5) for t in PUBS[role]}
    counts = collections.Counter()
    violations = set()

    def listen(topic, msg):
        expected_sender = 'fixture' if topic == CAMERA else 'perception'
        if topic not in EXPECTED[role] or msg.data != f'{run}/{release}/{expected_sender}':
            violations.add((topic, msg.data[:120])); return
        counts[topic] += 1

    for topic in SUBS[role]:
        node.create_subscription(String, topic, lambda msg, t=topic: listen(t, msg), 5)
    deadline = time.monotonic()+40
    next_send = 0
    while time.monotonic() < deadline:
        if time.monotonic() >= next_send:
            for pub in pubs.values():
                pub.publish(String(data=f'{run}/{release}/{role}'))
            next_send = time.monotonic()+0.20
        rclpy.spin_once(node, timeout_sec=0.1)
    node.destroy_node(); rclpy.shutdown()
    ok = not violations and all(counts[t] >= 3 for t in EXPECTED[role])
    print(json.dumps({'release': release, 'role': role, 'received': counts,
                      'unexpected': sorted(violations), 'passed': ok}))
    return int(not ok)


if __name__ == '__main__':
    raise SystemExit(main(*sys.argv[1:]))
