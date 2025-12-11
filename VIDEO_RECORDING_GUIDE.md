# Video Recording Feature

This feature allows recording of all camera feeds during teleoperation or policy inference, generating timestamped folders with metadata.

## Features

- Record all camera feeds (up to max_steps frames)
- Auto-generate timestamped folder structure
- Save complete metadata (time, model, task, etc.)
- Support for both teleoperation and policy inference
- Auto-stop when max_steps reached
- Robot returns to home position after recording stops

## Output Structure

```
vid/
├── 20251116_180530/          # Timestamped folder
│   ├── left.mp4              # Left camera video
│   ├── right.mp4             # Right camera video
│   ├── top.mp4               # Top camera video
│   └── metadata.json         # Recording metadata
└── 20251116_181245/
    ├── left.mp4
    ├── right.mp4
    ├── top.mp4
    └── metadata.json
```

## Metadata Content

```json
{
  "timestamp": "20251116_180530",
  "max_steps": 1000,
  "fps": 30,
  "total_frames": 847,
  "duration_seconds": 28.23,
  "mode": "teleoperation" or "recording",
  "robot_type": "bi_so100_follower",
  "teleop_type": "bi_so100_leader",
  "policy_path": "/path/to/checkpoint",
  "policy_type": "act",
  "task": "Push the plate to the middle and grab the block into it.",
  "dataset_repo_id": "thomas0829/bimanual_so101_push_and_grab"
}
```

## Usage

### 1. Recording during Teleoperation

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
  --display_data=true \
  --rec=true \
  --max_rec_steps=1000 \
  --rec_dir=vid
```

### 2. Recording during Policy Inference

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
  --display_data=false \
  --dataset.repo_id=thomas0829/eval_bimanual_so101_push_and_grab \
  --dataset.single_task="Push the plate to the middle and grab the block into it." \
  --policy.path="/home/prior/thomas/lerobot-v0.3.2/outputs/train/bimanual-act-push-and-grab/checkpoints/010000/pretrained_model" \
  --rec=true \
  --max_rec_steps=1000 \
  --rec_dir=vid
```

## Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `--rec` | `false` | Enable video recording |
| `--max_rec_steps` | `1000` | Maximum frames to record (auto-stops when reached) |
| `--rec_dir` | `vid` | Video output directory |

## Important Notes

1. **Auto-stop**: When `max_rec_steps` is reached, recording stops automatically and robot returns to home position
2. **File format**: Videos are saved as MP4 (H.264 encoding)
3. **Color space**: Automatic RGB to BGR conversion
4. **Memory**: Ensure sufficient disk space (1000 frames ≈ 50-200MB depending on resolution)
5. **Robot reset**: After recording stops (either by reaching max_steps or manual interrupt), robot automatically moves to home position before program exits

## Viewing Recorded Videos

```bash
# Check metadata
cat vid/20251116_180530/metadata.json

# Play videos
vlc vid/20251116_180530/left.mp4
vlc vid/20251116_180530/right.mp4
vlc vid/20251116_180530/top.mp4

# Or use ffplay
ffplay vid/20251116_180530/left.mp4
```

## Troubleshooting

### Video files too large
- Reduce `--max_rec_steps`
- Lower camera resolution

### Videos won't play
- Verify OpenCV installation: `python -c "import cv2; print(cv2.__version__)"`
- Check system has H.264 codec

### Fewer than expected frames
- Check if manually stopped (Ctrl+C)
- Review logs for errors

### Robot doesn't return to home
- Check if `go_to_home_pose()` is implemented for your robot
- Review logs for reset errors
