#!/usr/bin/env python3
"""
Analyze duration, frame count, and actual FPS of each episode in LeRobot dataset
"""
import json
import os
from pathlib import Path
import cv2
import numpy as np

def analyze_dataset(dataset_path):
    """Analyze statistical information of all episodes in dataset"""
    dataset_path = Path(dataset_path)
    
    # Read info from meta_data
    meta_path = dataset_path / "meta" / "info.json"
    if not meta_path.exists():
        print(f"❌ Cannot find {meta_path}")
        return
    
    with open(meta_path, 'r') as f:
        info = json.load(f)
    
    fps = info.get('fps', 30)
    print(f"📊 Dataset Information:")
    print(f"  - Dataset Path: {dataset_path}")
    print(f"  - Configured FPS: {fps}")
    print(f"  - Total Frames: {info.get('total_frames', 'N/A')}")
    print(f"  - Total Episodes: {info.get('total_episodes', 'N/A')}")
    print()
    
    # Analyze each episode
    episodes_data = []
    
    # Read parquet files in data directory
    data_dir = dataset_path / "data"
    if not data_dir.exists():
        print(f"❌ Cannot find data directory: {data_dir}")
        return
    
    # Find all episodes
    video_dir = dataset_path / "videos"
    if video_dir.exists():
        print("📹 Analyzing video files...")
        
        # Process chunk structure
        for chunk_dir in sorted(video_dir.glob("chunk-*")):
            if not chunk_dir.is_dir():
                continue
            
            for cam_dir in sorted(chunk_dir.iterdir()):
                if cam_dir.is_dir():
                    camera_name = cam_dir.name
                    print(f"\n  Camera: {camera_name}")
                    
                    video_files = sorted(cam_dir.glob("*.mp4"))
                    for video_file in video_files:
                        # Extract episode_index from filename (e.g., episode_000000.mp4)
                        ep_name = video_file.stem
                        if ep_name.startswith("episode_"):
                            ep_index = int(ep_name.split("_")[1])
                        else:
                            continue
                        
                        # Open video file to get information
                        cap = cv2.VideoCapture(str(video_file))
                        if not cap.isOpened():
                            print(f"    ⚠️  Cannot open video: {video_file}")
                            continue
                        
                        # Get video properties
                        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                        video_fps = cap.get(cv2.CAP_PROP_FPS)
                        video_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                        video_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                        duration = frame_count / video_fps if video_fps > 0 else 0
                        
                        cap.release()
                        
                        # Record episode data
                        episode_info = {
                            'episode': ep_index,
                            'camera': camera_name,
                            'frames': frame_count,
                            'video_fps': video_fps,
                            'duration_sec': duration,
                            'resolution': f"{video_width}x{video_height}",
                            'file_size_mb': video_file.stat().st_size / (1024 * 1024)
                        }
                        episodes_data.append(episode_info)
                        
                        # Real-time display
                        print(f"    Episode {ep_index:03d}: {frame_count:4d} frames, "
                              f"{video_fps:.2f} fps, {duration:.2f}s, "
                              f"{video_width}x{video_height}, "
                              f"{episode_info['file_size_mb']:.2f}MB")
    
    if not episodes_data:
        print("\n❌ No video files found")
        return
    
    # Group statistics by episode and camera
    print("\n" + "="*80)
    print("📈 Statistical Analysis:")
    print("="*80)
    
    # Group by episode
    from collections import defaultdict
    episodes_by_num = defaultdict(list)
    for ep_data in episodes_data:
        episodes_by_num[ep_data['episode']].append(ep_data)
    
    # Print summary information for each episode
    print("\nDetailed Episode Information:")
    print("-" * 80)
    print(f"{'Ep':>3} | {'Cams':>6} | {'Avg Frames':>10} | {'Avg FPS':>8} | {'Avg Dur':>8} | {'Total MB':>10}")
    print("-" * 80)
    
    all_durations = []
    all_frame_counts = []
    all_fps = []
    
    for ep_num in sorted(episodes_by_num.keys()):
        ep_list = episodes_by_num[ep_num]
        avg_frames = np.mean([ep['frames'] for ep in ep_list])
        avg_fps = np.mean([ep['video_fps'] for ep in ep_list])
        avg_duration = np.mean([ep['duration_sec'] for ep in ep_list])
        total_size = sum([ep['file_size_mb'] for ep in ep_list])
        
        all_durations.append(avg_duration)
        all_frame_counts.append(avg_frames)
        all_fps.append(avg_fps)
        
        print(f"{ep_num:3d} | {len(ep_list):6d} | {avg_frames:8.1f} | {avg_fps:8.2f} | {avg_duration:8.2f}s | {total_size:11.2f}")
    
    # Overall statistics
    print("-" * 80)
    print(f"\n🔍 Overall Statistics ({len(episodes_by_num)} episodes):")
    print(f"  Duration:")
    print(f"    - Shortest: {min(all_durations):.2f}s (Episode {all_durations.index(min(all_durations))})")
    print(f"    - Longest: {max(all_durations):.2f}s (Episode {all_durations.index(max(all_durations))})")
    print(f"    - Average: {np.mean(all_durations):.2f}s")
    print(f"    - Std Dev: {np.std(all_durations):.2f}s")
    
    print(f"\n  Frame Count:")
    print(f"    - Minimum: {min(all_frame_counts):.0f} frames (Episode {all_frame_counts.index(min(all_frame_counts))})")
    print(f"    - Maximum: {max(all_frame_counts):.0f} frames (Episode {all_frame_counts.index(max(all_frame_counts))})")
    print(f"    - Average: {np.mean(all_frame_counts):.0f} frames")
    print(f"    - Std Dev: {np.std(all_frame_counts):.2f} frames")
    
    print(f"\n  Actual FPS:")
    print(f"    - Minimum: {min(all_fps):.2f} (Episode {all_fps.index(min(all_fps))})")
    print(f"    - Maximum: {max(all_fps):.2f} (Episode {all_fps.index(max(all_fps))})")
    print(f"    - Average: {np.mean(all_fps):.2f}")
    print(f"    - Std Dev: {np.std(all_fps):.2f}")
    
    # Detect trends
    print(f"\n📉 Trend Analysis:")
    first_10_duration = np.mean(all_durations[:10]) if len(all_durations) >= 10 else np.mean(all_durations[:len(all_durations)//2])
    last_10_duration = np.mean(all_durations[-10:]) if len(all_durations) >= 10 else np.mean(all_durations[len(all_durations)//2:])
    duration_change = ((last_10_duration - first_10_duration) / first_10_duration) * 100
    
    first_10_frames = np.mean(all_frame_counts[:10]) if len(all_frame_counts) >= 10 else np.mean(all_frame_counts[:len(all_frame_counts)//2])
    last_10_frames = np.mean(all_frame_counts[-10:]) if len(all_frame_counts) >= 10 else np.mean(all_frame_counts[len(all_frame_counts)//2:])
    frames_change = ((last_10_frames - first_10_frames) / first_10_frames) * 100
    
    first_10_fps = np.mean(all_fps[:10]) if len(all_fps) >= 10 else np.mean(all_fps[:len(all_fps)//2])
    last_10_fps = np.mean(all_fps[-10:]) if len(all_fps) >= 10 else np.mean(all_fps[len(all_fps)//2:])
    fps_change = ((last_10_fps - first_10_fps) / first_10_fps) * 100
    
    print(f"  First 10 episodes avg duration: {first_10_duration:.2f}s")
    print(f"  Last 10 episodes avg duration: {last_10_duration:.2f}s")
    print(f"  Duration change: {duration_change:+.1f}%")
    
    print(f"\n  First 10 episodes avg frames: {first_10_frames:.0f}")
    print(f"  Last 10 episodes avg frames: {last_10_frames:.0f}")
    print(f"  Frame count change: {frames_change:+.1f}%")
    
    print(f"\n  First 10 episodes avg FPS: {first_10_fps:.2f}")
    print(f"  Last 10 episodes avg FPS: {last_10_fps:.2f}")
    print(f"  FPS change: {fps_change:+.1f}%")
    
    if duration_change < -20:
        print(f"\n⚠️  Warning: Later episodes duration significantly shortened by {abs(duration_change):.1f}%!")
        print(f"   This may be due to:")
        print(f"   1. Insufficient USB bandwidth (multiple cameras recording simultaneously)")
        print(f"   2. Insufficient system resources (CPU/memory)")
        print(f"   3. Camera driver issues (frame drops)")
    
    if fps_change < -20:
        print(f"\n⚠️  Warning: Later episodes FPS significantly dropped by {abs(fps_change):.1f}%!")
        print(f"   Recommend checking system resource usage")

if __name__ == "__main__":
    import sys
    
    # Default path
    default_path = Path.home() / ".cache/huggingface/lerobot/thomas0829/bimanual-so101-stacking-blocks-v2"
    
    if len(sys.argv) > 1:
        dataset_path = sys.argv[1]
    else:
        dataset_path = str(default_path)
        print(f"Using default dataset path: {dataset_path}")
        print()
    
    analyze_dataset(dataset_path)
