# VisiDroid Benchmark Integration

This integration allows your VisiDroid agent to run on the mobile-agent-bench dataset for standardized evaluation.

## Quick Start

### 1. Install the Benchmark Framework

```bash
# Make sure you're in the scripts directory
cd scripts

# Run the installation script
chmod +x install_benchmark.sh
./install_benchmark.sh
```

### 2. Run Your Agent on the Benchmark

```bash
# Basic usage
python run_visidroid_benchmark.py --app com.simplemobiletools.calculator --is_emulator

# With custom persona
python run_visidroid_benchmark.py --app com.simplemobiletools.notes.pro --profile_id jade --is_emulator

# With debug mode
python run_visidroid_benchmark.py --app com.simplemobiletools.filemanager.pro --debug --is_emulator
```

## How It Works

### Simple Integration

- Your existing VisiDroid agent runs unchanged
- The benchmark framework monitors task completion
- Both DroidBot (your agent) and ViewClient (benchmark) run simultaneously
- The benchmark automatically detects when tasks are completed

### Key Features

- **No changes to your agent**: Your existing agent code remains the same
- **Automatic task detection**: Benchmark detects task completion automatically
- **Comprehensive logging**: All actions, screenshots, and costs are logged
- **Standardized evaluation**: Compare with other mobile agents fairly

## Supported Apps

The benchmark includes tasks for these SimpleMobileTools apps:

- Calculator
- Calendar
- Contacts
- FileManager
- Gallery
- AppLauncher
- Messager
- MusicPlayer
- Notes
- Recorder

## Output

### Benchmark Logs

- Location: `./benchmark_logs/` (or custom `--log_dir`)
- Format: JSON files with action history, screenshots, and metrics
- Metrics: Success rate, step count, token usage, execution time

### Your Agent Logs

- Location: `../evaluation/benchmark/{app}/visidroid_run_{persona}_{timestamp}/`
- Format: Your existing agent logs and experiment data

## Metrics Calculated

### Success Rate

- **Formula**: `(Number of completed tasks) / (Total tasks)`
- **Detection**: Each task has custom completion criteria
- **Example**: Calculator task completes when result shows correct answer

### Performance Metrics

- **Steps per task**: Average actions needed
- **Token usage**: LLM input/output costs
- **Execution time**: Total time per task
- **Cost efficiency**: Tokens per successful task

## Example Output

```json
{
  "task": "calculator_add",
  "prompt": "Calculate the result of '3 + 5'",
  "finished": true,
  "actions": [
    {
      "action": "click button '3'",
      "step": 1,
      "input_tokens": 150,
      "output_tokens": 50,
      "screenshot": "path/to/screenshot.png"
    }
  ]
}
```

## Troubleshooting

### Import Error

If you get `ImportError: No module named 'mobile_agent_benchmark'`:

```bash
# Reinstall the benchmark
./install_benchmark.sh
```

### Device Connection Issues

Make sure your Android emulator is running:

```bash
# Check if emulator is connected
adb devices
```

### App Not Found

Make sure the APK file exists in `../target_apps/`:

```bash
ls ../target_apps/
```

## Advanced Usage

### Custom Task Configuration

You can modify the benchmark tasks in `mobile-agent-bench/src/mobile_agent_benchmark/configs/default.json`

### Custom Logging

The benchmark logs everything automatically, but you can also access your agent's detailed logs in the output directory.

### Multiple Runs

Each run creates a timestamped directory, so you can run multiple experiments and compare results.

## Integration Details

The integration works by:

1. **Creating a wrapper function** that takes benchmark prompts
2. **Running your agent** with the prompt as the ultimate goal
3. **Reporting actions** to the benchmark before/after execution
4. **Letting the benchmark** handle task completion detection
5. **Maintaining all your agent's capabilities** (multimodal, memory, etc.)

This approach ensures your agent's sophisticated features (multimodal reasoning, memory, reflection) are preserved while enabling standardized evaluation.
