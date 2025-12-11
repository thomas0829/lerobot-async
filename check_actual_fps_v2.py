#!/usr/bin/env python3
"""
Check actual recording timestamps and real FPS - V2 version
"""
import json
from pathlib import Path
import pyarrow.parquet as pq
import numpy as np
from collections import defaultdict

def analyze_timestamps(dataset_path):
    """Analyze timestamps in parquet data"""
    dataset_path = Path(dataset_path)
    
    # Read data
    data_dir = dataset_path / "data"
    parquet_files = list(data_dir.glob("*.parquet"))
    
    # If not found, try to find in chunk directories
    if not parquet_files:
        parquet_files = list(data_dir.glob("chunk-*/*.parquet"))
    
    if not parquet_files:
        print("Cannot find parquet files")
        return
    
    print(f"Found {len(parquet_files)} parquet files")
    
    # Read all data
    all_episodes = defaultdict(list)
    total_rows = 0
    columns = None
    
    for pf in sorted(parquet_files):
        table = pq.read_table(pf)
        if columns is None:
            columns = table.column_names
        
        # Extract required columns
        episode_indices = table['episode_index'].to_pylist()
        timestamps = table['timestamp'].to_pylist()
        
        for ep_idx, ts in zip(episode_indices, timestamps):
            all_episodes[ep_idx].append(ts)
            total_rows += 1
    
    print(f"\nTotal {total_rows} data rows")
    print(f"Columns: {columns[:5]}..." if len(columns) > 5 else f"Columns: {columns}")
    
    # Analyze by episode
    print(f"\nAnalyzing actual FPS for each episode:")
    print("="*90)
    print(f"{'Ep':>3} | {'Frames':>6} | {'Start':>10} | {'End':>10} | {'Duration':>9} | {'ActualFPS':>9} | {'AvgInt':>9} | {'StdInt':>9}")
    print("-"*90)
    
    results = []
    
    for ep_idx in sorted(all_episodes.keys()):
        timestamps = np.array(all_episodes[ep_idx])
        frame_count = len(timestamps)
        
        start_time = timestamps[0]
        end_time = timestamps[-1]
        duration = end_time - start_time
        
        if duration > 0:
            actual_fps = (frame_count - 1) / duration
        else:
            actual_fps = 0
        
        # Calculate frame intervals
        if len(timestamps) > 1:
            intervals = np.diff(timestamps)
            avg_interval = np.mean(intervals)
            std_interval = np.std(intervals)
            min_interval = np.min(intervals)
            max_interval = np.max(intervals)
        else:
            avg_interval = 0
            std_interval = 0
            min_interval = 0
            max_interval = 0
        
        results.append({
            'episode': ep_idx,
            'frames': frame_count,
            'duration': duration,
            'actual_fps': actual_fps,
            'avg_interval': avg_interval,
            'std_interval': std_interval,
            'min_interval': min_interval,
            'max_interval': max_interval
        })
        
        print(f"{ep_idx:3d} | {frame_count:6d} | {start_time:10.3f} | {end_time:10.3f} | "
              f"{duration:8.2f}s | {actual_fps:8.2f} | {avg_interval:8.4f}s | {std_interval:8.4f}s")
    
    print("="*90)
    
    # Overall statistics
    all_fps = np.array([r['actual_fps'] for r in results])
    all_intervals = np.array([r['avg_interval'] for r in results])
    all_std_intervals = np.array([r['std_interval'] for r in results])
    
    print(f"\nOverall Statistics:")
    print(f"  Actual FPS:")
    print(f"    - Average: {np.mean(all_fps):.2f}")
    print(f"    - Std Dev: {np.std(all_fps):.2f}")
    print(f"    - Min: {np.min(all_fps):.2f} (Episode {np.argmin(all_fps)})")
    print(f"    - Max: {np.max(all_fps):.2f} (Episode {np.argmax(all_fps)})")
    
    print(f"\n  Frame Intervals (seconds):")
    print(f"    - Average: {np.mean(all_intervals):.4f}")
    print(f"    - Avg Std Dev: {np.mean(all_std_intervals):.4f}")
    
    # Check anomalies
    print(f"\n⚠️  Anomaly Detection:")
    low_fps_count = np.sum(all_fps < 25)
    if low_fps_count > 0:
        print(f"  {low_fps_count} episodes with FPS below 25:")
        for r in results:
            if r['actual_fps'] < 25:
                print(f"    Episode {r['episode']}: {r['actual_fps']:.2f} fps")
    else:
        print(f"  ✅ All episodes have normal FPS (>=25 fps)")
    
    high_std_count = np.sum(all_std_intervals > 0.01)
    if high_std_count > 0:
        print(f"\n  {high_std_count} episodes with unstable frame intervals (std>0.01s):")
        for r in results:
            if r['std_interval'] > 0.01:
                print(f"    Episode {r['episode']}: std={r['std_interval']:.4f}s "
                      f"(min={r['min_interval']:.4f}, max={r['max_interval']:.4f})")
    else:
        print(f"  ✅ All episodes have stable frame intervals")
    
    # Trend analysis
    print(f"\n📉 FPS Trend Analysis:")
    first_10_fps = np.mean(all_fps[:10])
    last_10_fps = np.mean(all_fps[-10:])
    fps_change = ((last_10_fps - first_10_fps) / first_10_fps) * 100
    
    print(f"  First 10 episodes avg FPS: {first_10_fps:.2f}")
    print(f"  Last 10 episodes avg FPS: {last_10_fps:.2f}")
    print(f"  FPS change: {fps_change:+.1f}%")
    
    if abs(fps_change) > 5:
        print(f"\n  ⚠️ Significant FPS change detected!")
    else:
        print(f"\n  ✅ FPS remains stable")
    
    # Check for frame drops
    print(f"\n📊 Frame Drop Detection:")
    for r in results:
        if r['max_interval'] > 0.1:  # Interval >100ms
            print(f"  Episode {r['episode']}: Max interval {r['max_interval']:.4f}s (possible frame drop)")

if __name__ == "__main__":
    import sys
    
    default_path = Path.home() / ".cache/huggingface/lerobot/thomas0829/bimanual-so101-stacking-blocks-v2"
    
    if len(sys.argv) > 1:
        dataset_path = sys.argv[1]
    else:
        dataset_path = str(default_path)
        print(f"Using default dataset path: {dataset_path}\n")
    
    analyze_timestamps(dataset_path)
