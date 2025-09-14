import json
import csv
import os
import argparse


def sanitize_filename(name):
    """Replace slashes and other problematic characters in a filename."""
    return name.replace("/", "_").replace("\\", "_")


def make_csv_report_train_only(result_dir):
    # Only collect *_train.json files
    json_files = []
    for root, _, files in os.walk(result_dir):
        for file in files:
            if file.endswith("_train.json"):
                json_files.append(os.path.join(root, file))

    if not json_files:
        print(f"No *_train.json files found in {result_dir}")
        return

    sanitized_result_dir = sanitize_filename(result_dir)
    csv_filename = f"{sanitized_result_dir}_train_merged.csv"

    with open(csv_filename, "w", newline="", encoding="utf-8") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(
            [
                "App Name",
                "Type",
                "Task",
                "Summary",
                "Task Result",
                "Steps Count",
                "History Action",
                "Optimization",
                "Reflections",
            ]
        )

        for json_path in json_files:
            filename = os.path.basename(json_path)
            parts = filename.replace(".json", "").split("_")
            if len(parts) >= 2:
                app_name = "_".join(parts[:-1])
                file_type = parts[-1]
            else:
                app_name = filename.replace(".json", "")
                file_type = ""

            with open(json_path, "r", encoding="utf-8") as f:
                json_data = json.load(f)

            for task, entries in json_data.items():
                for entry in entries:
                    if not isinstance(entry, dict):
                        print(f"Skipping invalid entry in {json_path}, task: {task}")
                        continue

                    history_action = entry.get("history_action", "")
                    num_steps = len(history_action.split("\n")) if history_action else 0

                    writer.writerow(
                        [
                            app_name,
                            file_type,
                            task,
                            entry.get("summary", ""),
                            entry.get("task_result", ""),
                            num_steps,
                            history_action,
                            entry.get("optimization", ""),
                            entry.get("reflections", ""),
                        ]
                    )

    print(f"CSV report generated: {csv_filename}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Merge all *_train.json data from evaluation_v2 into a single CSV"
    )
    parser.add_argument(
        "--result_dir",
        type=str,
        help="Root evaluation directory",
        default="evaluation_v2",
    )
    args = parser.parse_args()

    make_csv_report_train_only(result_dir=args.result_dir)
    