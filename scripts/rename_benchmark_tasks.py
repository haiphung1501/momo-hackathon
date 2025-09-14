import os
import sys
import json
import argparse
import csv
import re
from typing import Dict, Optional


def load_prompt_to_taskname_map(csv_path: str) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            prompt = row.get('prompt')
            task_name = row.get('task_name')
            if prompt and task_name:
                mapping[prompt.strip()] = task_name.strip()
    return mapping


def extract_timestamp_suffix(name: str) -> Optional[str]:
    # Matches ..._YYYYMMDD_HHMMSS at the end
    m = re.search(r'_(\d{8}_\d{6})$', name)
    if m:
        return m.group(1)
    return None


def find_task_folders(benchmark_root: str):
    # Yields (task_dir_path, run_dir_path)
    for pkg in os.listdir(benchmark_root):
        pkg_dir = os.path.join(benchmark_root, pkg)
        if not os.path.isdir(pkg_dir):
            continue
        for run_dir in os.listdir(pkg_dir):
            if not run_dir.startswith('visidroid_run_'):
                continue
            run_dir_path = os.path.join(pkg_dir, run_dir)
            if not os.path.isdir(run_dir_path):
                continue
            for leaf in os.listdir(run_dir_path):
                leaf_path = os.path.join(run_dir_path, leaf)
                if not os.path.isdir(leaf_path):
                    continue
                agent_cfg = os.path.join(leaf_path, 'agent_config.json')
                if os.path.isfile(agent_cfg):
                    yield leaf_path, run_dir_path


def get_prompt_from_agent_config(agent_cfg_path: str) -> Optional[str]:
    try:
        with open(agent_cfg_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        persona = data.get('persona', {})
        prompt = persona.get('ultimate_goal')
        if isinstance(prompt, str):
            return prompt.strip()
    except Exception:
        return None
    return None


def unique_target_dir(base_dir: str, desired_name: str) -> str:
    target = os.path.join(base_dir, desired_name)
    if not os.path.exists(target):
        return target
    i = 1
    while True:
        candidate = os.path.join(base_dir, f"{desired_name}_{i}")
        if not os.path.exists(candidate):
            return candidate
        i += 1


def main():
    parser = argparse.ArgumentParser(description='Rename benchmark task folders from prompt to task_name using CSV mapping')
    parser.add_argument('--benchmark_root', type=str, required=True, help='Path to evaluation/benchmark directory')
    parser.add_argument('--csv', type=str, required=True, help='Path to benchmark_report_gt.csv')
    parser.add_argument('--keep_timestamp', action='store_true', help='Keep the original timestamp suffix when renaming')
    args = parser.parse_args()

    mapping = load_prompt_to_taskname_map(args.csv)

    if len(mapping) == 0:
        print('No mapping loaded from CSV. Abort.')
        sys.exit(1)

    renamed = 0
    skipped = 0

    for task_dir, run_dir in find_task_folders(args.benchmark_root):
        leaf_name = os.path.basename(task_dir)
        agent_cfg = os.path.join(task_dir, 'agent_config.json')
        prompt = get_prompt_from_agent_config(agent_cfg)
        if not prompt:
            print(f'[SKIP] No prompt found in {agent_cfg}')
            skipped += 1
            continue
        task_name = mapping.get(prompt)
        if not task_name:
            print(f'[SKIP] Prompt not found in mapping: {prompt}')
            skipped += 1
            continue

        # Determine new folder name
        new_name = task_name
        if args.keep_timestamp:
            ts = extract_timestamp_suffix(leaf_name)
            if ts:
                new_name = f"{task_name}_{ts}"

        # If already correctly named, skip
        if leaf_name == new_name:
            print(f'[OK] Already named: {leaf_name}')
            continue

        target_path = unique_target_dir(run_dir, new_name)
        print(f'[RENAME] {leaf_name} -> {os.path.basename(target_path)}')
        os.rename(task_dir, target_path)
        renamed += 1

    print(f'Done. Renamed: {renamed}, Skipped: {skipped}')


if __name__ == '__main__':
    main()

