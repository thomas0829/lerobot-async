#!/usr/bin/env python3
"""
Check actual recording timestamps and real FPS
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
    print(f"Columns: {columns}")
    
    # Group by episode
    episodes = df.groupby('episode_index')
    
    print(f"\nAnalyzing actual FPS for each episode:")
    print("="*80)
    print(f"{'Ep':>3} | {'Frames':>6} | {'Start':>10} | {'End':>10} | {'Duration(s)':>11} | {'ActualFPS':>9} | {'TargetFPS':>9}")
    print("-"*80)
    
    results = []
    
    for ep_idx, group in episodes:
        frame_count = len(group)
        timestamps = group['timestamp'].values
        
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
            target_fps = 1 / avg_interval if avg_interval > 0 else 0
        else:
            avg_interval = 0
            std_interval = 0
            min_interval = 0
            max_interval = 0
            target_fps = 0
        
        results.append({
            'episode': ep_idx,
            'frames': frame_count,
            'duration': duration,
            'actual_fps': actual_fps,
            'target_fps': target_fps,
            'avg_interval': avg_interval,
            'std_interval': std_interval,
            'min_interval': min_interval,
            'max_interval': max_interval
        })
        
        print(f"{ep_idx:3d} | {frame_count:6d} | {start_time:10.3f} | {end_time:10.3f} | {duration:9.3f} | {actual_fps:8.2f} | {target_fps:8.2f}")
    
    print("="*80)
    
    # Overall statistics
    results_df = pd.DataFrame(results)
    
    print(f"\nOverall Statistics:")
    print(f"  Actual FPS:")
    print(f"    - Average: {results_df['actual_fps'].mean():.2f}")
    print(f"    - Std Dev: {results_df['actual_fps'].std():.2f}")
    print(f"    - Min: {results_df['actual_fps'].min():.2f} (Episode {results_df['actual_fps'].idxmin()})")
    print(f"    - Max: {results_df['actual_fps'].max():.2f} (Episode {results_df['actual_fps'].idxmax()})")
    
    print(f"\n  Frame Intervals (seconds):")
    print(f"    - Average: {results_df['avg_interval'].mean():.4f}")
    print(f"    - Avg Std Dev: {results_df['std_interval'].mean():.4f}")
    
    # Check anomalies
    print(f"\n⚠️  Anomaly Detection:")
    low_fps_episodes = results_df[results_df['actual_fps'] < 25]
    if len(low_fps_episodes) > 0:
        print(f"  {len(low_fps_episodes)} episodes with FPS below 25:")
        for idx, row in low_fps_episodes.iterrows():
            print(f"    Episode {row['episode']}: {row['actual_fps']:.2f} fps")
    else:
        print(f"  ✅ All episodes have normal FPS (>=25 fps)")
    
    high_std_episodes = results_df[results_df['std_interval'] > 0.01]
    if len(high_std_episodes) > 0:
        print(f"\n  {len(high_std_episodes)} episodes with unstable frame intervals (std>0.01s):")
        for idx, row in high_std_episodes.iterrows():
            print(f"    Episode {row['episode']}: std={row['std_interval']:.4f}s "
                  f"(min={row['min_interval']:.4f}, max={row['max_interval']:.4f})")
    else:
        print(f"  ✅ All episodes have stable frame intervals")
    
    # Trend analysis
    print(f"\n📉 FPS Trend Analysis:")
    first_10_fps = results_df.iloc[:10]['actual_fps'].mean()
    last_10_fps = results_df.iloc[-10:]['actual_fps'].mean()
    fps_change = ((last_10_fps - first_10_fps) / first_10_fps) * 100
    
    print(f"  First 10 episodes avg FPS: {first_10_fps:.2f}")
    print(f"  Last 10 episodes avg FPS: {last_10_fps:.2f}")
    print(f"  FPS change: {fps_change:+.1f}%")
    
    if abs(fps_change) > 5:
        print(f"\n  ⚠️ Significant FPS change detected!")
    else:
        print(f"\n  ✅ FPS remains stable")

if __name__ == "__main__":
    import sys
    
    default_path = Path.home() / ".cache/huggingface/lerobot/thomas0829/bimanual-so101-stacking-blocks-v2"
    
    if len(sys.argv) > 1:
        dataset_path = sys.argv[1]
    else:
        dataset_path = str(default_path)
        print(f"Using default dataset path: {dataset_path}\n")
    
    analyze_timestamps(dataset_path)
