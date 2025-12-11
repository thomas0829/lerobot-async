"""
Video recording utility for teleoperation and inference.

Allows recording camera feeds during robot operation with metadata logging.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict

import cv2
import numpy as np


class VideoRecorder:
    """Record video from multiple cameras with metadata."""

    def __init__(self, output_dir: str, fps: int = 30, max_steps: int = 1000, metadata: dict = None):
        """
        Initialize VideoRecorder.
        
        Args:
            output_dir: Base directory for video output (e.g., "vid")
            fps: Frames per second for video recording
            max_steps: Maximum number of frames to record
            metadata: Additional metadata to save (e.g., policy info, task, robot type)
        """
        self.fps = fps
        self.max_steps = max_steps
        self.frame_count = 0
        self.step_count = 0
        self.is_recording = False
        self.video_writers = {}
        self.camera_shapes = {}
        self.output_dir = output_dir
        
        # Store metadata
        self.metadata = metadata or {}
        
        # Create task folder name from task description
        task = self.metadata.get('task', 'unknown_task')
        # Simplify task name for folder: remove dots and special chars, replace spaces with underscores
        task_folder = task.replace('.', '').replace(' ', '_').replace('/', '_')[:50].lower()
        
        # Create timestamped folder inside task folder (vid/task_name/YYYYMMDD_HHMMSS)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        full_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.output_path = Path(output_dir) / task_folder / timestamp
        self.output_path.mkdir(parents=True, exist_ok=True)
        
        # Video filename is just the timestamp
        self.video_filename = f"{timestamp}.mp4"
        self.temp_avi_filename = f"{timestamp}_temp.avi"
        
        self.metadata['timestamp'] = full_timestamp
        self.metadata['fps'] = fps
        self.metadata['max_steps'] = max_steps
        
        logging.info(f"VideoRecorder initialized. Output: {self.output_path / self.video_filename}")

    def start_recording(self, camera_shapes: dict):
        """
        Start recording with top camera only.
        
        Args:
            camera_shapes: Dictionary mapping camera names to (height, width, channels)
        """
        # Find top camera (handle different naming conventions)
        top_key = None
        for key in camera_shapes.keys():
            if 'top' in key.lower():
                top_key = key
                break
        
        if top_key is None:
            available_cameras = ', '.join(camera_shapes.keys())
            raise ValueError(f"Top camera not found. Available cameras: {available_cameras}")
        
        self.camera_shapes = {top_key: camera_shapes[top_key]}
        
        shape = camera_shapes[top_key]
        height, width = shape[0], shape[1]
        
        # Record to temporary AVI file with MJPEG (reliable)
        temp_output_file = str(self.output_path / self.temp_avi_filename)
        
        # Use MJPEG codec with AVI - most reliable for recording
        fourcc = cv2.VideoWriter_fourcc(*'MJPG')
        writer = cv2.VideoWriter(temp_output_file, fourcc, self.fps, (width, height))
        
        if not writer.isOpened():
            raise RuntimeError(f"Failed to open VideoWriter for top camera")
        
        self.video_writers[top_key] = writer
        logging.info(f"Started recording {top_key} at {width}x{height} to temp file (will convert to MP4)")
        
        self.is_recording = True
        self.frame_count = 0

    def record_frame(self, frames: dict) -> bool:
        """
        Record a frame from top camera only.
        
        Args:
            frames: Dictionary mapping camera names to frame arrays
            
        Returns:
            bool: True if recording continues, False if max_steps reached
        """
        if not self.is_recording:
            return True
        
        # Find top camera frame (handle different naming conventions)
        top_key = None
        for key in frames.keys():
            if 'top' in key.lower():
                top_key = key
                break
        
        if top_key is None:
            logging.warning(f"Top camera frame not found. Available: {', '.join(frames.keys())}")
            return True
        
        frame = frames[top_key]
        
        # Check if frame needs transpose from (C, H, W) to (H, W, C)
        if frame.shape[0] in [1, 3, 4]:  # Likely (C, H, W) format
            frame = np.transpose(frame, (1, 2, 0))
        
        # Ensure frame is uint8
        if frame.dtype != np.uint8:
            if frame.max() <= 1.0:
                frame = (frame * 255).astype(np.uint8)
            else:
                frame = frame.astype(np.uint8)
        
        # Ensure frame is contiguous in memory
        frame = np.ascontiguousarray(frame)
        
        # Convert RGB to BGR for OpenCV
        if frame.shape[2] == 3:
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        
        # Write to the video writer (use the key from start_recording)
        writer_key = list(self.video_writers.keys())[0]
        self.video_writers[writer_key].write(frame)
        self.frame_count += 1
        
        # Check if max steps reached
        if self.frame_count >= self.max_steps:
            logging.info(f"Reached max recording steps ({self.max_steps})")
            return False
        
        return True

    def stop_recording(self):
        """Stop recording and convert to MP4."""
        if not self.is_recording:
            return
        
        # Release video writer
        for writer in self.video_writers.values():
            writer.release()
        
        if self.video_writers:
            logging.info("Stopped recording, converting to MP4...")
        
        self.video_writers.clear()
        self.is_recording = False
        
        # Convert AVI to MP4 using ffmpeg
        temp_file = self.output_path / self.temp_avi_filename
        output_file = self.output_path / self.video_filename
        
        import subprocess
        try:
            cmd = [
                'ffmpeg', '-i', str(temp_file),
                '-c:v', 'libx264',
                '-preset', 'fast',
                '-crf', '23',
                '-pix_fmt', 'yuv420p',
                '-y', str(output_file)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            
            if result.returncode == 0:
                logging.info(f"Successfully converted to MP4: {output_file}")
                # Remove temporary AVI file
                temp_file.unlink()
            else:
                logging.error(f"FFmpeg conversion failed: {result.stderr}")
                # Keep the AVI file as fallback
                logging.warning(f"Keeping temporary AVI file: {temp_file}")
        except Exception as e:
            logging.error(f"Error during conversion: {e}")
            logging.warning(f"Keeping temporary AVI file: {temp_file}")
        
        # Save metadata alongside video file
        self.metadata['frame_count'] = self.frame_count
        self.metadata['duration_seconds'] = self.frame_count / self.fps
        self.metadata['video_file'] = self.video_filename
        
        metadata_file = self.output_path / "metadata.json"
        with open(metadata_file, 'w') as f:
            json.dump(self.metadata, f, indent=2)
        
        logging.info(f"Recording stopped. {self.frame_count} frames saved")
        logging.info(f"Final video: {self.output_path / self.video_filename}")
        logging.info(f"Metadata saved to {metadata_file}")
    
    def save_summary(self):
        """Save summary to vid/recordings.json and sync with actual files."""
        summary_file = Path(self.output_dir) / "recordings.json"
        
        # First, sync recordings.json with actual video files
        self._sync_recordings_json(summary_file)
        
        # Load existing recordings
        recordings = []
        if summary_file.exists():
            with open(summary_file, 'r') as f:
                recordings = json.load(f)
        
        # Add new recording with relative path: task_folder/timestamp_folder/video_filename
        # self.output_path is like: vid/task_name/YYYYMMDD_HHMMSS
        # We need: task_name/YYYYMMDD_HHMMSS/video.mp4
        task_folder = self.output_path.parent.name  # task_name
        timestamp_folder = self.output_path.name     # YYYYMMDD_HHMMSS
        recording_entry = {
            "timestamp": self.metadata.get('timestamp', ''),
            "video_path": f"{task_folder}/{timestamp_folder}/{self.video_filename}",
            "task": self.metadata.get('task', ''),
            "policy": self.metadata.get('policy_path', ''),
            "robot_type": self.metadata.get('robot_type', ''),
            "frame_count": self.frame_count,
            "duration_seconds": self.frame_count / self.fps,
            "estimated_success_rate": None
        }
        recordings.append(recording_entry)
        
        # Save updated recordings
        with open(summary_file, 'w') as f:
            json.dump(recordings, f, indent=2)
        
        logging.info(f"Summary saved to {summary_file}")
    
    def _sync_recordings_json(self, summary_file: Path):
        """
        Sync recordings.json with actual video files in vid/ directory.
        Remove entries for videos that no longer exist.
        """
        if not summary_file.exists():
            return
        
        try:
            # Load existing recordings
            with open(summary_file, 'r') as f:
                recordings = json.load(f)
            
            # Check which videos still exist
            valid_recordings = []
            vid_dir = Path(self.output_dir)
            
            for recording in recordings:
                video_path = vid_dir / recording['video_path']
                if video_path.exists():
                    valid_recordings.append(recording)
                else:
                    logging.info(f"Removing missing video from recordings.json: {recording['video_path']}")
            
            # Save cleaned up recordings
            if len(valid_recordings) != len(recordings):
                with open(summary_file, 'w') as f:
                    json.dump(valid_recordings, f, indent=2)
                logging.info(f"Synced recordings.json: {len(recordings)} -> {len(valid_recordings)} entries")
        
        except Exception as e:
            logging.warning(f"Failed to sync recordings.json: {e}")

    def is_max_steps_reached(self) -> bool:
        """Check if maximum steps have been reached."""
        return self.step_count >= self.max_steps

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - ensure recording is stopped."""
        if self.is_recording:
            self.stop_recording()
