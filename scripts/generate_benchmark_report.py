#!/usr/bin/env python3
"""
Enhanced script to generate CSV report from benchmark logs.
Structure: app | task_name | success | agent_steps | min_steps | max_steps | actions
"""

import os
import json
import csv
from collections import defaultdict
import statistics

def extract_actions_from_task_data(task_data):
    """
    Extract all actions from the actions array.
    
    Args:
        task_data: Dictionary containing task data
        
    Returns:
        List of action descriptions as strings
    """
    actions = []
    
    # Look for actions array in the task data
    actions_array = task_data.get('actions', [])
    
    for action_entry in actions_array:
        action_description = action_entry.get('action', '')
        if action_description and action_description != 'init':
            actions.append(action_description)
    
    return actions

def generate_benchmark_report(benchmark_logs_dir="benchmark_logs", output_file="benchmark_report.csv"):
    """
    Generate CSV report from benchmark logs with one run per task.
    
    Args:
        benchmark_logs_dir: Path to benchmark logs directory
        output_file: Output CSV file name
    """
    
    # Dictionary to store results: {app: {task: {'success_runs': [], 'failure_runs': []}}}
    results = defaultdict(lambda: defaultdict(lambda: {
        'success_runs': [],
        'failure_runs': []
    }))
    
    # Walk through all app directories
    for app_name in os.listdir(benchmark_logs_dir):
        app_path = os.path.join(benchmark_logs_dir, app_name)
        
        if not os.path.isdir(app_path):
            continue
            
        print(f"Processing app: {app_name}")
        
        # Walk through all timestamp directories
        for timestamp_dir in os.listdir(app_path):
            timestamp_path = os.path.join(app_path, timestamp_dir)
            
            if not os.path.isdir(timestamp_path):
                continue
                
            # Walk through all task directories
            for task_dir in os.listdir(timestamp_path):
                task_path = os.path.join(timestamp_path, task_dir)
                
                if not os.path.isdir(task_path):
                    continue
                    
                # Look for the JSON file
                json_file = os.path.join(task_path, f"{task_dir}.json")
                
                if os.path.exists(json_file):
                    try:
                        with open(json_file, 'r') as f:
                            task_data = json.load(f)
                            
                        task_name = task_data.get('task', task_dir)
                        finished = task_data.get('finished', False)
                        prompt = task_data.get('prompt', '')
                        
                        # Get step information
                        min_steps = task_data.get('min_steps')
                        max_steps = task_data.get('max_steps')
                        agent_total_steps = task_data.get('agent_total_steps', 0)
                        
                        # Extract actions
                        actions = extract_actions_from_task_data(task_data)
                        
                        # Store run data
                        run_data = {
                            'finished': finished,
                            'agent_total_steps': agent_total_steps,
                            'min_steps': min_steps,
                            'max_steps': max_steps,
                            'actions': actions,
                            'prompt': prompt,
                            'timestamp': timestamp_dir,
                            'task_dir': task_dir
                        }
                        
                        if finished:
                            results[app_name][task_name]['success_runs'].append(run_data)
                        else:
                            results[app_name][task_name]['failure_runs'].append(run_data)
                            
                    except Exception as e:
                        print(f"Error reading {json_file}: {e}")
    
    # Write CSV report
    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        
        # Write header
        writer.writerow([
            'app', 'task_name', 'prompt', 'success', 'agent_steps', 
            'min_steps', 'max_steps', 'actions'
        ])
        
        # Write data - one row per task, prioritizing success runs
        for app_name in sorted(results.keys()):
            for task_name in sorted(results[app_name].keys()):
                data = results[app_name][task_name]
                
                # Select the best run: success first, then failure
                selected_run = None
                if data['success_runs']:
                    # Take the first success run
                    selected_run = data['success_runs'][0]
                elif data['failure_runs']:
                    # Take the first failure run if no success
                    selected_run = data['failure_runs'][0]
                
                if selected_run:
                    # Format actions as newline-separated string
                    actions_text = '\n'.join(selected_run['actions'])
                    
                    writer.writerow([
                        app_name,
                        task_name,
                        selected_run.get('prompt', ''),
                        selected_run['finished'],
                        selected_run['agent_total_steps'],
                        selected_run['min_steps'] or 0,
                        selected_run['max_steps'] or 0,
                        actions_text
                    ])
    
    print(f"Report generated: {output_file}")
    
    # Print app success rates
    print(f"\nApp Success Rates:")
    print("-" * 70)
    app_success_rates = []
    
    for app_name in sorted(results.keys()):
        app_tasks = results[app_name]
        app_total_tasks = len(app_tasks)
        app_success_tasks = 0
        
        for task_data in app_tasks.values():
            # Count as success if we have at least one success run
            if task_data['success_runs']:
                app_success_tasks += 1
        
        if app_total_tasks > 0:
            app_success_rate = app_success_tasks / app_total_tasks * 100
            app_success_rates.append((app_name, app_success_rate, app_total_tasks, app_success_tasks))
            print(f"{app_name:20} | {app_success_rate:6.1f}% | {app_success_tasks:3d}/{app_total_tasks:3d} tasks")
        else:
            print(f"{app_name:20} | No tasks found")
    
    # Sort by success rate (lowest first) and show top/bottom performers
    if app_success_rates:
        app_success_rates.sort(key=lambda x: x[1])  # Sort by success rate
        
        print(f"\nLowest Success Rate Apps:")
        print("-" * 50)
        for app_name, success_rate, total_tasks, success_tasks in app_success_rates[:5]:
            print(f"{app_name:20} | {success_rate:6.1f}% | {success_tasks:3d}/{total_tasks:3d} tasks")
        
        print(f"\nHighest Success Rate Apps:")
        print("-" * 50)
        for app_name, success_rate, total_tasks, success_tasks in app_success_rates[-5:]:
            print(f"{app_name:20} | {success_rate:6.1f}% | {success_tasks:3d}/{total_tasks:3d} tasks")
    
    # Print overall summary
    total_tasks = sum(len(tasks) for tasks in results.values())
    total_success_tasks = 0
    all_agent_steps = []
    
    for app_tasks in results.values():
        for task_data in app_tasks.values():
            # Count as success if we have at least one success run
            if task_data['success_runs']:
                total_success_tasks += 1
                # Add agent steps from the first success run
                all_agent_steps.append(task_data['success_runs'][0]['agent_total_steps'])
            elif task_data['failure_runs']:
                # Add agent steps from the first failure run
                all_agent_steps.append(task_data['failure_runs'][0]['agent_total_steps'])
    
    print(f"\nOverall Summary:")
    print(f"Total apps: {len(results)}")
    print(f"Total tasks: {total_tasks}")
    print(f"Total successful tasks: {total_success_tasks}")
    print(f"Overall success rate: {total_success_tasks/total_tasks*100:.1f}%" if total_tasks > 0 else "No tasks found")
    
    if all_agent_steps:
        print(f"Agent step statistics:")
        print(f"  Average steps per task: {statistics.mean(all_agent_steps):.1f}")
        print(f"  Min steps: {min(all_agent_steps)}")
        print(f"  Max steps: {max(all_agent_steps)}")
        print(f"  Median steps: {statistics.median(all_agent_steps):.1f}")

if __name__ == "__main__":
    import sys
    
    # Allow command line arguments
    logs_dir = sys.argv[1] if len(sys.argv) > 1 else "benchmark_logs"
    output_file = sys.argv[2] if len(sys.argv) > 2 else "benchmark_report.csv"
    
    generate_benchmark_report(logs_dir, output_file) 