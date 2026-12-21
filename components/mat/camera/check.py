"""Exercise the packaged native callbacks and ROS outputs using one in-memory RGB-D pair."""
import json
import time

import cv2
import numpy as np
import rclpy
from gz.msgs10.image_pb2 import Image
from sensor_msgs.msg import CompressedImage
from std_msgs.msg import String

from camera_compressor import CameraCompressor


def frame(fmt, step, data):
    msg = Image(width=2, height=2, step=step, data=data)
    msg.pixel_format_type = msg.DESCRIPTOR.fields_by_name['pixel_format_type'].enum_type.values_by_name[fmt].number
    msg.header.stamp.sec = 7
    msg.header.data.add(key='frame_id', value=['camera_optical'])
    return msg


rclpy.init()
node = CameraCompressor()
assert node.raw_transport == 'gz'
recv = {}
subs = []
for suffix, cls in [('color/image_compressed', CompressedImage), ('depth/image_compressed', CompressedImage), ('compression_trace', String)]:
    subs.append(node.create_subscription(cls, '/robot_1/camera/' + suffix, lambda m, s=suffix: recv.update({s: m}), 10))
deadline = time.monotonic() + 10
while not all(sub.get_publisher_count() == 1 for sub in subs):
    if time.monotonic() > deadline:
        raise RuntimeError('missing compressor publishers')
    rclpy.spin_once(node, timeout_sec=0.1)
assert node.count_publishers('/robot_1/camera/capture_trace') == 0
node.gz_receive('rgb', frame('RGB_INT8', 6, bytes([255, 0, 0]) * 4))
node.gz_receive('depth', frame('R_FLOAT32', 8, np.full(4, 1.25, dtype='<f4').tobytes()))
while len(recv) != 3:
    if time.monotonic() > deadline:
        raise RuntimeError('missing RGB-D or diagnostic output')
    rclpy.spin_once(node, timeout_sec=0.1)
depth = recv['depth/image_compressed']
assert np.all(cv2.imdecode(np.frombuffer(depth.data, np.uint8), cv2.IMREAD_UNCHANGED) == 1250)
assert cv2.imdecode(np.frombuffer(recv['color/image_compressed'].data, np.uint8), cv2.IMREAD_COLOR).shape == (2, 2, 3)
assert depth.header.frame_id == 'camera_optical' and depth.header.stamp.sec == 7
trace = json.loads(recv['compression_trace'].data)
assert trace['schema'] == 'semantic-compression/v1' and trace['input_transport'] == 'gz'
assert trace['stamp_ns'] == trace['depth_stamp_ns'] == 7_000_000_000
node.destroy_node()
rclpy.shutdown()
