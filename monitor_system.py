#!/usr/bin/env python3
"""
Monitor system resource usage - Detect memory leaks and performance degradation
"""
import psutil
import time
import os
from pathlib import Path

def monitor_system_resources(duration_seconds=300, interval_seconds=5):
    """
    Monitor system resource usage
    
    Args:
        duration_seconds: Total monitoring duration (seconds)
        interval_seconds: Sampling interval (seconds)
    """
    print(f"Starting system resource monitoring for {duration_seconds}s, sampling every {interval_seconds}s")
    print("=" * 100)
    print(f"{'Time(s)':>8} | {'CPU%':>6} | {'Mem%':>7} | {'MemMB':>9} | {'AvailMB':>8} | "
          f"{'Swap%':>6} | {'DiskR MB/s':>11} | {'DiskW MB/s':>11}")
    print("-" * 100)
    
    process = psutil.Process(os.getpid())
    parent_process = psutil.Process(os.getppid())
    
    # Record initial disk IO
    disk_io_start = psutil.disk_io_counters()
    
    data_points = []
    start_time = time.time()
    
    try:
        for i in range(int(duration_seconds / interval_seconds)):
            current_time = time.time() - start_time
            
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=1)
            
            # Memory usage
            mem = psutil.virtual_memory()
            mem_percent = mem.percent
            mem_used_mb = mem.used / 1024 / 1024
            mem_available_mb = mem.available / 1024 / 1024
            
            # Swap usage
            swap = psutil.swap_memory()
            swap_percent = swap.percent
            
            # Disk IO
            disk_io_end = psutil.disk_io_counters()
            disk_read_mb = (disk_io_end.read_bytes - disk_io_start.read_bytes) / 1024 / 1024 / interval_seconds
            disk_write_mb = (disk_io_end.write_bytes - disk_io_start.write_bytes) / 1024 / 1024 / interval_seconds
            disk_io_start = disk_io_end
            
            # Record data
            data_point = {
                'time': current_time,
                'cpu': cpu_percent,
                'mem_percent': mem_percent,
                'mem_mb': mem_used_mb,
                'available_mb': mem_available_mb,
                'swap': swap_percent,
                'disk_read': disk_read_mb,
                'disk_write': disk_write_mb
            }
            data_points.append(data_point)
            
            # Print
            print(f"{current_time:8.1f} | {cpu_percent:6.1f} | {mem_percent:7.1f} | "
                  f"{mem_used_mb:9.1f} | {mem_available_mb:8.1f} | {swap_percent:6.1f} | "
                  f"{disk_read_mb:11.2f} | {disk_write_mb:11.2f}")
            
            time.sleep(interval_seconds)
    
    except KeyboardInterrupt:
        print("\nMonitoring interrupted")
    
    print("=" * 100)
    
    # Statistical analysis
    if len(data_points) > 1:
        print("\n📊 Statistical Analysis:")
        
        import numpy as np
        
        cpu_values = [d['cpu'] for d in data_points]
        mem_values = [d['mem_mb'] for d in data_points]
        
        print(f"\nCPU Usage:")
        print(f"  Average: {np.mean(cpu_values):.1f}%")
        print(f"  Max: {np.max(cpu_values):.1f}%")
        print(f"  Min: {np.min(cpu_values):.1f}%")
        
        print(f"\nMemory Usage:")
        print(f"  Start: {mem_values[0]:.1f} MB")
        print(f"  End: {mem_values[-1]:.1f} MB")
        print(f"  Growth: {mem_values[-1] - mem_values[0]:.1f} MB")
        print(f"  Max: {np.max(mem_values):.1f} MB")
        
        # Detect memory leak
        if len(mem_values) >= 3:
            # Simple linear regression to detect trend
            x = np.array(range(len(mem_values)))
            y = np.array(mem_values)
            slope = np.polyfit(x, y, 1)[0]
            
            if slope > 1:  # Growth >1MB per sample
                print(f"\n⚠️  Warning: Continuous memory growth detected, rate: {slope:.2f} MB/sample")
                print(f"   Estimated growth per minute: {slope * 60 / interval_seconds:.2f} MB")
            else:
                print(f"\n✅ Memory usage is stable")

def check_lerobot_processes():
    """Check resource usage of LeRobot related processes"""
    print("\n🔍 Checking LeRobot Related Processes:")
    print("=" * 100)
    
    found_processes = []
    
    for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'cpu_percent', 'memory_percent']):
        try:
            cmdline = ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
            if 'lerobot' in cmdline.lower() or 'python' in proc.info['name'].lower():
                if any(keyword in cmdline for keyword in ['record', 'lerobot-record', 'opencv', 'camera']):
                    found_processes.append({
                        'pid': proc.info['pid'],
                        'name': proc.info['name'],
                        'cmdline': cmdline[:80] + '...' if len(cmdline) > 80 else cmdline,
                        'cpu': proc.info['cpu_percent'],
                        'mem': proc.info['memory_percent']
                    })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    
    if found_processes:
        print(f"{'PID':>7} | {'Name':>15} | {'CPU%':>6} | {'Mem%':>7} | Command")
        print("-" * 100)
        for p in found_processes:
            print(f"{p['pid']:7d} | {p['name']:>15} | {p['cpu']:6.1f} | {p['mem']:7.2f} | {p['cmdline']}")
    else:
        print("No running LeRobot processes found")

def check_camera_threads():
    """Check thread count of current process"""
    print("\n🧵 Thread Check:")
    print("=" * 50)
    
    process = psutil.Process()
    num_threads = process.num_threads()
    print(f"Current process thread count: {num_threads}")
    
    try:
        threads = process.threads()
        print(f"Thread details: {len(threads)} threads")
        for i, thread in enumerate(threads[:10]):  # Show first 10 only
            print(f"  Thread {i}: id={thread.id}, user_time={thread.user_time:.2f}s, system_time={thread.system_time:.2f}s")
    except AttributeError:
        print("無法獲取Thread details（需要更高權限）")

if __name__ == "__main__":
    import sys
    
    print("🔧 LeRobot System Resource Monitoring Tool\n")
    
    # Check processes
    check_lerobot_processes()
    
    # Check threads
    check_camera_threads()
    
    # If arguments provided, perform continuous monitoring
    if len(sys.argv) > 1:
        try:
            duration = int(sys.argv[1])
        except ValueError:
            duration = 300
    else:
        print("\nTip: Run 'python monitor_system.py <seconds>' for continuous monitoring")
        print("Example: python monitor_system.py 300  (monitor for 5 minutes)")
        sys.exit(0)
    
    interval = 5 if len(sys.argv) <= 2 else int(sys.argv[2])
    
    print(f"\nStarting continuous monitoring for {duration} seconds...")
    monitor_system_resources(duration, interval)
