#!/usr/bin/env python3
"""
Run policy inference with video recording.

This script runs a trained policy on a robot and records the camera feeds.

Example usage:
```bash
lerobot-record \
  --robot.type=bi_so100_follower \
  --robot.left_arm_port=/dev/ttyACM3 \
  --robot.right_arm_port=/dev/ttyACM0 \
  --robot.id=bimanual_follower \
  --robot.cameras='{ 
    left: {type: opencv, index_or_path: 8, width: 640, height: 480, "fps": 30}, 
    right: {type: opencv, index_or_path: 0, width: 640, height: 480, "fps": 30}, 
    top: {type: opencv, index_or_path: 6, width: 640, height: 480, fps: 30}
    }' \
  --policy.path="/path/to/checkpoint" \
  --rec=true \
  --max_rec_steps=1000
```

Or with teleoperation:
```bash
lerobot-teleoperate \
  --robot.type=bi_so100_follower \
  --robot.left_arm_port=/dev/ttyACM3 \
  --robot.right_arm_port=/dev/ttyACM0 \
  --robot.id=bimanual_follower \
  --robot.cameras='{ 
    left: {type: opencv, index_or_path: 8, width: 640, height: 480, "fps": 30}, 
    right: {type: opencv, index_or_path: 0, width: 640, height: 480, "fps": 30}, 
    top: {type: opencv, index_or_path: 6, width: 640, height: 480, fps: 30}
    }' \
  --teleop.type=bi_so100_leader \
  --teleop.left_arm_port=/dev/ttyACM2 \
  --teleop.right_arm_port=/dev/ttyACM1 \
  --teleop.id=bimanual_leader \
  --rec=true \
  --max_rec_steps=1000 \
  --display_data=true
```
"""

# The video recording functionality is already integrated into:
# 1. lerobot-teleoperate: Use --rec=true to enable recording during teleoperation
# 2. lerobot-record: Use --rec=true to enable recording during policy inference or dataset collection

# Additional parameters:
# --max_rec_steps: Maximum number of frames to record (default: 1000)
# --rec_dir: Output directory for videos (default: "vid")

# Output structure:
# vid/
#   YYYYMMDD_HHMMSS/
#     left.mp4
#     right.mp4
#     top.mp4
#     metadata.json

print(__doc__)
