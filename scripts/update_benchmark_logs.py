#!/usr/bin/env python3
"""
Script to update existing benchmark log JSON files to add missing fields:
- min_steps
- max_steps  
- agent_total_steps
"""

import os
import json
import sys
from pathlib import Path

# Try to import benchmark framework at module level
try:
    from mobile_agent_benchmark.bench_task import Task
    from mobile_agent_benchmark.tasks import *
    BENCHMARK_AVAILABLE = True
except ImportError:
    print("Warning: Could not import mobile_agent_benchmark, will use default values")
    BENCHMARK_AVAILABLE = False

def get_task_info_from_benchmark(task_name):
    """Get task information from the benchmark framework"""
    if not BENCHMARK_AVAILABLE:
        return {'min_steps': 1, 'max_steps': 20}
    
    try:
        # Find the task class
        task_class = None
        for clazz in Task.__subclasses__():
            if clazz().task_name == task_name:
                task_class = clazz
                break
        
        if task_class:
            task_instance = task_class()
            return {
                'min_steps': task_instance.min_steps,
                'max_steps': task_instance.max_steps
            }
        else:
            print(f"Warning: Could not find task class for {task_name}")
            return {'min_steps': 1, 'max_steps': 20}  # Default values
            
    except Exception as e:
        print(f"Warning: Error getting task info for {task_name}: {e}")
        return {'min_steps': 1, 'max_steps': 20}

def count_agent_steps(actions):
    """Count actual agent steps (excluding 'init' action)"""
    if not actions:
        return 0
    return len([action for action in actions if action.get('action') != 'init'])

def update_json_file(file_path):
    """Update a single JSON file with missing fields"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Check if fields already exist
        needs_update = False
        if 'min_steps' not in data:
            needs_update = True
        if 'max_steps' not in data:
            needs_update = True
        if 'agent_total_steps' not in data:
            needs_update = True
        
        if not needs_update:
            print(f"  ✓ {os.path.basename(file_path)} already has all fields")
            return False
        
        # Get task information from benchmark
        task_name = data.get('task', '')
        task_info = get_task_info_from_benchmark(task_name)
        
        # Add missing fields
        if 'min_steps' not in data:
            data['min_steps'] = task_info['min_steps']
        if 'max_steps' not in data:
            data['max_steps'] = task_info['max_steps']
        if 'agent_total_steps' not in data:
            data['agent_total_steps'] = count_agent_steps(data.get('actions', []))
        
        # Write back to file
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        
        print(f"  ✓ Updated {os.path.basename(file_path)}")
        return True
        
    except Exception as e:
        print(f"  ✗ Error updating {os.path.basename(file_path)}: {e}")
        return False

def update_benchmark_logs(benchmark_logs_dir):
    """Update all JSON files in benchmark logs directory"""
    benchmark_logs_path = Path(benchmark_logs_dir)
    
    if not benchmark_logs_path.exists():
        print(f"Error: Directory {benchmark_logs_dir} does not exist")
        return
    
    print(f"Updating benchmark logs in: {benchmark_logs_path}")
    print("=" * 60)
    
    updated_count = 0
    total_count = 0
    
    # Walk through all app directories
    for app_dir in benchmark_logs_path.iterdir():
        if not app_dir.is_dir():
            continue
            
        print(f"\nProcessing app: {app_dir.name}")
        
        # Walk through all timestamp directories
        for timestamp_dir in app_dir.iterdir():
            if not timestamp_dir.is_dir():
                continue
                
            # Walk through all task directories
            for task_dir in timestamp_dir.iterdir():
                if not task_dir.is_dir():
                    continue
                    
                # Look for JSON file
                json_file = task_dir / f"{task_dir.name}.json"
                if json_file.exists():
                    total_count += 1
                    print(f"  Processing: {json_file}")
                    
                    if update_json_file(json_file):
                        updated_count += 1
    
    print("\n" + "=" * 60)
    print(f"Summary:")
    print(f"  Total JSON files found: {total_count}")
    print(f"  Files updated: {updated_count}")
    print(f"  Files already up-to-date: {total_count - updated_count}")
    
    if updated_count > 0:
        print(f"\n✓ Successfully updated {updated_count} files!")
    else:
        print(f"\n✓ All files are already up-to-date!")

def main():
    if len(sys.argv) > 1:
        benchmark_logs_dir = sys.argv[1]
    else:
        benchmark_logs_dir = "benchmark_logs"
    
    print("Benchmark Logs Updater")
    print("Adds min_steps, max_steps, and agent_total_steps to existing JSON files")
    print()
    
    # Confirm with user
    response = input(f"Update files in '{benchmark_logs_dir}'? (y/N): ")
    if response.lower() not in ['y', 'yes']:
        print("Update cancelled.")
        return
    
    update_benchmark_logs(benchmark_logs_dir)

if __name__ == "__main__":
    main() 