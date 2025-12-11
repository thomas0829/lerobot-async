# Copyright 2024 The HuggingFace Inc. team. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Simple script to control a robot from teleoperation.

Example:

```shell
python -m lerobot.teleoperate \
    --robot.type=so101_follower \
    --robot.port=/dev/tty.usbmodem58760431541 \
    --robot.cameras="{ front: {type: opencv, index_or_path: 0, width: 1920, height: 1080, fps: 30}}" \
    --robot.id=black \
    --teleop.type=so101_leader \
    --teleop.port=/dev/tty.usbmodem58760431551 \
    --teleop.id=blue \
    --display_data=true
```

Example teleoperation with bimanual so100:

```shell
python -m lerobot.teleoperate \
  --robot.type=bi_so100_follower \
  --robot.left_arm_port=/dev/tty.usbmodem5A460851411 \
  --robot.right_arm_port=/dev/tty.usbmodem5A460812391 \
  --robot.id=bimanual_follower \
  --robot.cameras='{
    left: {"type": "opencv", "index_or_path": 0, "width": 1920, "height": 1080, "fps": 30},
    top: {"type": "opencv", "index_or_path": 1, "width": 1920, "height": 1080, "fps": 30},
    right: {"type": "opencv", "index_or_path": 2, "width": 1920, "height": 1080, "fps": 30}
  }' \
  --teleop.type=bi_so100_leader \
  --teleop.left_arm_port=/dev/tty.usbmodem5A460828611 \
  --teleop.right_arm_port=/dev/tty.usbmodem5A460826981 \
  --teleop.id=bimanual_leader \
  --display_data=true
```

"""

import logging
import time
from dataclasses import asdict, dataclass
from pprint import pformat

import draccus
import rerun as rr

from lerobot.cameras.opencv.configuration_opencv import OpenCVCameraConfig  # noqa: F401
from lerobot.cameras.realsense.configuration_realsense import RealSenseCameraConfig  # noqa: F401
from lerobot.robots import (  # noqa: F401
    Robot,
    RobotConfig,
    bi_so100_follower,
    hope_jr,
    koch_follower,
    make_robot_from_config,
    so100_follower,
    so101_follower,
)
from lerobot.teleoperators import (  # noqa: F401
    Teleoperator,
    TeleoperatorConfig,
    bi_so100_leader,
    gamepad,
    homunculus,
    koch_leader,
    make_teleoperator_from_config,
    so100_leader,
    so101_leader,
)
from lerobot.utils.robot_utils import busy_wait
from lerobot.utils.utils import init_logging, move_cursor_up
from lerobot.utils.video_recorder import VideoRecorder
from lerobot.utils.visualization_utils import _init_rerun, log_rerun_data


@dataclass
class TeleoperateConfig:
    # TODO: pepijn, steven: if more robots require multiple teleoperators (like lekiwi) its good to make this possibele in teleop.py and record.py with List[Teleoperator]
    teleop: TeleoperatorConfig
    robot: RobotConfig
    # Limit the maximum frames per second.
    fps: int = 60
    teleop_time_s: float | None = None
    # Display all cameras on screen
    display_data: bool = False
    # Enable video recording
    rec: bool = False
    # Task description (required when rec=True)
    task: str | None = None
    # Maximum recording steps (frames, only used when rec=True)
    max_rec_steps: int = 1000
    # Video output directory (only used when rec=True)
    rec_dir: str = "vid"


def teleop_loop(
    teleop: Teleoperator,
    robot: Robot,
    fps: int,
    display_data: bool = False,
    duration: float | None = None,
    video_recorder: VideoRecorder | None = None,
):
    display_len = max(len(key) for key in robot.action_features)
    start = time.perf_counter()
    while True:
        loop_start = time.perf_counter()
        action = teleop.get_action()
        if display_data:
            observation = robot.get_observation()
            log_rerun_data(observation, action)

        # Record video frames if enabled
        if video_recorder and video_recorder.is_recording:
            observation = robot.get_observation()
            frames = {}
            # Extract all camera frames - check both formats
            for cam_name, cam_obs in observation.items():
                # Standard format: observation.images.camera_name
                if cam_name.startswith("observation.images."):
                    cam_key = cam_name.replace("observation.images.", "")
                    if hasattr(cam_obs, 'numpy'):
                        frames[cam_key] = cam_obs.numpy()
                    else:
                        frames[cam_key] = cam_obs
                # Direct format: camera_name (like 'left', 'right', 'top')
                elif hasattr(cam_obs, 'shape') and len(cam_obs.shape) == 3:
                    if cam_obs.shape[0] in [1, 3, 4] or cam_obs.shape[2] in [1, 3, 4]:
                        if hasattr(cam_obs, 'numpy'):
                            frames[cam_name] = cam_obs.numpy()
                        else:
                            frames[cam_name] = cam_obs
            
            # Record frames and check if max steps reached
            if not video_recorder.record_frame(frames):
                logging.info("Max recording steps reached, stopping...")
                return

        robot.send_action(action)
        dt_s = time.perf_counter() - loop_start
        busy_wait(1 / fps - dt_s)

        loop_s = time.perf_counter() - loop_start

        print("\n" + "-" * (display_len + 10))
        print(f"{'NAME':<{display_len}} | {'NORM':>7}")
        for motor, value in action.items():
            print(f"{motor:<{display_len}} | {value:>7.2f}")
        print(f"\ntime: {loop_s * 1e3:.2f}ms ({1 / loop_s:.0f} Hz)")

        if duration is not None and time.perf_counter() - start >= duration:
            return

        move_cursor_up(len(action) + 5)


@draccus.wrap()
def teleoperate(cfg: TeleoperateConfig):
    init_logging()
    logging.info(pformat(asdict(cfg)))
    
    # Validate recording parameters
    if cfg.rec:
        if not cfg.task:
            raise ValueError("--task is required when --rec=true")
        logging.info(f"Video recording enabled: task='{cfg.task}', max_steps={cfg.max_rec_steps}")
        
        # When recording, use camera fps instead of default teleoperation fps
        if hasattr(cfg.robot, 'cameras') and cfg.robot.cameras:
            # Get fps from first camera configuration
            for cam_config in cfg.robot.cameras.values():
                if hasattr(cam_config, 'fps'):
                    cfg.fps = cam_config.fps
                    logging.info(f"Using camera fps for recording: {cfg.fps}")
                    break
    
    if cfg.display_data:
        _init_rerun(session_name="teleoperation")

    teleop = make_teleoperator_from_config(cfg.teleop)
    robot = make_robot_from_config(cfg.robot)

    teleop.connect()
    robot.connect()

    # Warm-up cameras to stabilize frame capture
    if len(robot.cameras) > 0:
        logging.info(f"Warming up {len(robot.cameras)} camera(s) for 5 seconds...")
        
        # First, align follower to leader position once
        action = teleop.get_action()
        robot.send_action(action)
        logging.info("Aligned follower to leader position")
        
        logging.info("Please position the robot at the desired starting position during warm-up.")
        warmup_start = time.perf_counter()
        warmup_frames = 0
        while time.perf_counter() - warmup_start < 5.0:
            for cam in robot.cameras.values():
                _ = cam.async_read(timeout_ms=1000)
            warmup_frames += 1
            time.sleep(1.0 / cfg.fps)
        logging.info(f"Camera warm-up complete! Read {warmup_frames} frames.")

    # Save initial robot position to return to at end (after camera warm-up and positioning)
    initial_observation = robot.get_observation()
    
    initial_position = {}
    for k, v in initial_observation.items():
        if 'observation.state' in k:
            # Remove 'observation.state.' prefix for action keys
            action_key = k.replace('observation.state.', '')
            initial_position[action_key] = v
    
    # If no observation.state keys found, try to use action_features directly
    if not initial_position and hasattr(robot, 'action_features'):
        for action_key in robot.action_features:
            state_key = f'observation.state.{action_key}'
            if state_key in initial_observation:
                initial_position[action_key] = initial_observation[state_key]
            elif action_key in initial_observation:
                initial_position[action_key] = initial_observation[action_key]
    
    logging.info(f"Saved initial robot position with {len(initial_position)} state values")
    logging.info("Starting teleoperation. Press Ctrl+C to stop or wait for max steps.")
    logging.info("=" * 50)

    # Initialize video recorder if enabled
    video_recorder = None
    if cfg.rec:
        metadata = {
            "mode": "teleoperation",
            "task": cfg.task,
            "fps": cfg.fps,
            "robot_type": cfg.robot.type,
            "teleop_type": cfg.teleop.type,
        }
        video_recorder = VideoRecorder(
            output_dir=cfg.rec_dir,
            max_steps=cfg.max_rec_steps,
            fps=cfg.fps,
            metadata=metadata,
        )
        
        # Get camera shapes for initialization
        observation = robot.get_observation()
        camera_shapes = {}
        
        # First try the standard format: observation.images.camera_name
        for cam_name, cam_obs in observation.items():
            if cam_name.startswith("observation.images."):
                cam_key = cam_name.replace("observation.images.", "")
                # cam_obs shape is (C, H, W), we need (H, W, C)
                camera_shapes[cam_key] = (cam_obs.shape[1], cam_obs.shape[2], cam_obs.shape[0])
        
        # If no images found, check if cameras are directly in observation (like 'left', 'right', 'top')
        if not camera_shapes:
            for cam_name, cam_obs in observation.items():
                # Check if this is a camera (has shape and is image-like)
                if hasattr(cam_obs, 'shape') and len(cam_obs.shape) == 3:
                    # Assume it's a camera if shape is (C, H, W) or (H, W, C)
                    if cam_obs.shape[0] in [1, 3, 4]:  # (C, H, W) format
                        camera_shapes[cam_name] = (cam_obs.shape[1], cam_obs.shape[2], cam_obs.shape[0])
                    elif cam_obs.shape[2] in [1, 3, 4]:  # (H, W, C) format
                        camera_shapes[cam_name] = cam_obs.shape
        
        video_recorder.start_recording(camera_shapes)
        logging.info(f"Video recording enabled: max {cfg.max_rec_steps} steps")

    try:
        teleop_loop(
            teleop,
            robot,
            cfg.fps,
            display_data=cfg.display_data,
            duration=cfg.teleop_time_s,
            video_recorder=video_recorder,
        )
    except KeyboardInterrupt:
        pass
    finally:
        # Clear the terminal output from teleoperation loop
        print("\n" * 3)
        
        # Stop video recorder if active
        if video_recorder:
            if video_recorder.is_recording:
                video_recorder.stop_recording()
            video_recorder.save_summary()
        
        # Always move robot back to initial position
        if initial_position:
            logging.info(f"Moving robot to initial position with {len(initial_position)} actions...")
            logging.info(f"Initial position keys: {list(initial_position.keys())}")
            try:
                # Get current position
                current_observation = robot.get_observation()
                current_position = {}
                for action_key in initial_position.keys():
                    state_key = f'observation.state.{action_key}'
                    if state_key in current_observation:
                        current_position[action_key] = current_observation[state_key]
                    elif action_key in current_observation:
                        current_position[action_key] = current_observation[action_key]
                
                # Interpolate from current to initial position over 3 seconds
                steps = 90  # 3 seconds at 30 fps
                for i in range(steps + 1):
                    alpha = i / steps
                    interpolated_action = {}
                    for key in initial_position.keys():
                        if key in current_position:
                            current_val = current_position[key]
                            target_val = initial_position[key]
                            interpolated_action[key] = current_val + alpha * (target_val - current_val)
                        else:
                            interpolated_action[key] = initial_position[key]
                    
                    robot.send_action(interpolated_action)
                    time.sleep(1.0 / 30.0)  # 30 fps
                
                logging.info("Robot returned to initial position")
            except Exception as e:
                logging.error(f"Failed to move robot to initial position: {e}")
                import traceback
                logging.error(traceback.format_exc())
        else:
            logging.warning("No initial position saved, skipping return to home")
        
        if cfg.display_data:
            rr.rerun_shutdown()
        teleop.disconnect()
        robot.disconnect()


def main():
    teleoperate()


if __name__ == "__main__":
    main()
