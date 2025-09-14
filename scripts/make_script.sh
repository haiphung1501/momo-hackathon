#!/bin/bash

# Loop from 0 to 20
for x in {0..20}
do
  # Run the Python script with dynamic arguments
  python make_script.py --project "applauncher_$x" --package_name "com.simplemobiletools.applauncher" --result_dir "../evaluation/Final/applauncher_final/task_$x/training_phase/train"
  
  # Check if the command was successful
  if [ $? -ne 0 ]; then
    echo "An error occurred while processing x=$x"
    continue
  fi
done
