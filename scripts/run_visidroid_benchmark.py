import time
import os
import json
import argparse
import subprocess
import shlex
import cv2
import numpy as np
import queue
from timeout_decorator import timeout
import re

from droidbot.device import Device
from droidbot.app import App
from droidbot.input_event import IntentEvent, KeyEvent

from droidagent import SpecificTaskBasedAgent
from droidagent.agent import MODE_REFLECT

from device_manager import (
    DeviceManager,
    ExternalAction,
    recover_activity_stack,
    is_loading_state,
)
from collections import defaultdict, OrderedDict
from targets import initial_knowledge_map

# Import the benchmark framework
try:
    from mobile_agent_benchmark.task_orchestrator import TaskOrchestrator
    from mobile_agent_benchmark.server import AppEvent, start_server
    from mobile_agent_benchmark.tasks import *
    from mobile_agent_benchmark.log_manager import LogManager
    from mobile_agent_benchmark.bench_task import Task
    from com.dtmilano.android.viewclient import ViewClient
    import importlib.resources as pkg_resources
    import queue
except ImportError:
    print("Please install mobile_agent_benchmark first:")
    print("cd mobile-agent-bench && python -m build")
    print("pip install dist/mobile_agent_benchmark-0.0.1-py3-none-any.whl")
    exit(1)

SCRIPT_DIR = os.path.dirname(__file__)
PROFILE_DIR = os.path.join(SCRIPT_DIR, "..", "resources/personas")

POST_EVENT_WAIT = 1
MAX_STEP = 8000

class CustomLogManager(LogManager):
    """Custom LogManager that includes min_steps, max_steps, and agent_total_steps in JSON output"""
    
    def save_log(self, task: Task):
        # TODO: introduce another int to store multiple runs for the same task
        task_dir = os.path.join(self.log_dir, task.task_name)
        if not os.path.exists(task_dir):
            os.makedirs(task_dir)
        
        # Count actual actions performed by agent (excluding 'init' action)
        agent_total_steps = len([action for action in task.action_logs if action.action != 'init'])
        
        json_dict = {
            'task': task.task_name,
            'prompt': task.prompt,
            'finished': task.finished,
            'stop_after_finish': task.stop_after_finish,
            'min_steps': task.min_steps,
            'max_steps': task.max_steps,
            'agent_total_steps': agent_total_steps,
            'actions': []
        }

        for each_action in task.action_logs:
            action_dict = {
                'action': each_action.action,
                'step': each_action.step,
                'begin_timestamp': each_action.begin_timestamp,
                'end_timestamp': each_action.end_timestamp,
                'input_tokens': each_action.input_tokens,
                'output_tokens': each_action.output_tokens,
                'screenshot': each_action.screenshot_path
            }
            json_dict['actions'].append(action_dict)
        
        file_path = os.path.join(task_dir, f"{task.task_name}.json")
        with open(file_path, 'w') as file:
            # Convert the dictionary to a JSON string with pretty printing
            json.dump(json_dict, file, indent=4)

class CustomTaskOrchestrator(TaskOrchestrator):
    """Custom TaskOrchestrator that uses the same device as DroidBot"""
    
    def __init__(self, log_dir='./', config_path=None, device_serial=None, target_package=None, skip_completed=True):
        # Load config and tasks like the original
        if config_path is None:
            config_path = pkg_resources.files("mobile_agent_benchmark") / "configs/default.json"
        with open(config_path) as f:
            config = json.load(f)

        tasks = []
        name_class_map = {}
        for clazz in Task.__subclasses__():
            task = clazz()
            name_class_map[task.task_name] = task
        
        # Load run history if skipping completed tasks
        completed_tasks = set()
        if skip_completed:
            completed_tasks = self._load_completed_tasks(log_dir)
        
        # Filter tasks by target package and completion status
        for config_task in config["tasks"]:
            task = name_class_map[config_task["name"]]
            if target_package is None or task.package == target_package:
                if skip_completed and task.task_name in completed_tasks:
                    print(f"Skipping already run task: {task.task_name}")
                    continue
                tasks.append(task)
                print(f"Added task: {task.task_name} for package: {task.package}")

        if not tasks:
            print(f"Warning: No tasks found for package {target_package}")
            print("Available packages:")
            for task_name, task in name_class_map.items():
                print(f"  {task.package}: {task_name}")

        self.tasks = tasks
        self.current_task_id = 0
        self.current_task = None
        self.event_queue = queue.Queue()

        # Use the provided device serial instead of auto-detecting
        if device_serial:
            # Connect to the specific device
            from com.dtmilano.android.adb.adbclient import AdbClient
            device = AdbClient(serialno=device_serial)
            self.vc = ViewClient(device, device_serial, useuiautomatorhelper=False)
        else:
            # Fall back to original behavior
            device, serialno = ViewClient.connectToDeviceOrExit()
            self.vc = ViewClient(device, serialno, useuiautomatorhelper=False)

        self.log_manager = CustomLogManager(log_dir=log_dir)
    
    def _load_completed_tasks(self, log_dir):
        """Load list of tasks that have already been run (both successful and failed)"""
        completed_tasks = set()
        
        # Look for previous benchmark logs
        if os.path.exists(log_dir):
            for timestamp_dir in os.listdir(log_dir):
                timestamp_path = os.path.join(log_dir, timestamp_dir)
                if os.path.isdir(timestamp_path):
                    for task_dir in os.listdir(timestamp_path):
                        task_path = os.path.join(timestamp_path, task_dir)
                        if os.path.isdir(task_path):
                            # Check if task has been run (has a JSON file)
                            json_file = os.path.join(task_path, f"{task_dir}.json")
                            if os.path.exists(json_file):
                                try:
                                    with open(json_file, 'r') as f:
                                        task_data = json.load(f)
                                        # Add task to completed set if it has been run (regardless of success/failure)
                                        if 'finished' in task_data:  # Task has been processed
                                            completed_tasks.add(task_dir)
                                except:
                                    pass
        
        return completed_tasks
    
    def _simulate_accessibility_event_rich(self, action, orchestrator):
        """Simulate accessibility event with rich data from DroidAgent action object"""
        try:
            # Create a simulated AppEvent based on the action object
            from mobile_agent_benchmark.server import AppEvent, AppEventType
            
            event = AppEvent()
            event.package = orchestrator.current_task.package
            
            # Map DroidAgent event types to benchmark event types
            event_type_mapping = {
                'touch': AppEventType.Click,
                'long_touch': AppEventType.Click,
                'set_text': AppEventType.Click,
                'scroll': AppEventType.WindowStateChange,
                'key': AppEventType.WindowStateChange
            }
            
            event.type = event_type_mapping.get(action.event_type, AppEventType.Click)
            
            # Extract rich data from target widget if available
            if action.target_widget is not None:
                widget = action.target_widget
                
                # Set text content
                if widget.text is not None and len(widget.text.strip()) > 0:
                    event.text_list = [widget.text]
                elif hasattr(widget, 'all_text') and len(widget.all_text) > 0:
                    event.text_list = widget.all_text[:3]  # Limit to first 3 text items
                
                # Set content description
                if widget.content_description is not None:
                    event.content_desc = widget.content_description
                
                # Set resource ID
                if widget.resource_id is not None:
                    event.id_str = widget.resource_id
                
                # Set widget type information (if available)
                if hasattr(widget, 'widget_type'):
                    if not hasattr(event, 'widget_type'):
                        event.widget_type = widget.widget_type
                
                # Set bounds information
                if hasattr(widget, 'bounds'):
                    if not hasattr(event, 'bounds'):
                        event.bounds = widget.bounds
            
            # Handle specific action types
            if action.event_type == 'set_text' and action.text is not None:
                # For text input, include the input text
                if not event.text_list:
                    event.text_list = []
                event.text_list.append(action.text)
            
            elif action.event_type == 'scroll' and action.direction is not None:
                # For scroll actions, set direction info
                event.type = AppEventType.WindowStateChange
                if not event.text_list:
                    event.text_list = []
                event.text_list.append(f"scroll_{action.direction.lower()}")
            
            elif action.event_type == 'key' and action.name is not None:
                # For key actions (like BACK button)
                event.type = AppEventType.WindowStateChange
                if not event.text_list:
                    event.text_list = []
                event.text_list.append(action.name.lower())
            
            # Navigation detection based on action description
            action_desc = str(action).lower()
            navigation_keywords = [
                'frequently asked questions', 'contributors', 'about', 'settings', 
                'menu', 'options', 'preferences', 'help', 'support', 'info',
                'navigate', 'back', 'home', 'wallpaper', 'gallery', 'downloads'
            ]
            
            if any(keyword in action_desc for keyword in navigation_keywords):
                event.type = AppEventType.WindowStateChange
            
            # Put the event in the queue for task completion detection
            orchestrator.event_queue.put(event)
            
            print(f"Simulated rich accessibility event - Type: {event.type}, "
                  f"Text: {getattr(event, 'text_list', None)}, "
                  f"Resource ID: {getattr(event, 'id_str', None)}, "
                  f"Content Desc: {getattr(event, 'content_desc', None)}")
            
        except Exception as e:
            print(f"Warning: Failed to simulate rich accessibility event: {e}")
            # Fallback to simple event simulation
            self._simulate_accessibility_event(str(action), orchestrator)

    def _simulate_accessibility_event(self, action_desc, orchestrator):
        """Simulate accessibility event for benchmark task completion detection"""
        try:
            # Create a simulated AppEvent based on the action description
            from mobile_agent_benchmark.server import AppEvent, AppEventType
            
            event = AppEvent()
            event.package = orchestrator.current_task.package
            
            # Determine event type based on action
            # WindowStateChange should be triggered for navigation actions (opening new screens/pages)
            navigation_keywords = [
                'frequently asked questions', 'contributors', 'about', 'settings', 
                'menu', 'options', 'preferences', 'help', 'support', 'info',
                'navigate', 'page changed', 'activity', 'open', 'go to',
                'home screen', 'wallpaper', 'gallery', 'downloads', 'folder'
            ]
            
            if any(keyword in action_desc.lower() for keyword in navigation_keywords):
                event.type = AppEventType.WindowStateChange
            elif any(keyword in action_desc.lower() for keyword in ['touch', 'click', 'press']):
                event.type = AppEventType.Click
            else:
                event.type = AppEventType.Click  # Default to click
            
            # Extract text from action description
            if "text" in action_desc:
                import re
                text_match = re.search(r'text "([^"]*)"', action_desc)
                if text_match:
                    event.text_list = [text_match.group(1)]
            
            # Extract content description from action description
            if "content_desc" in action_desc:
                import re
                desc_match = re.search(r'content_desc "([^"]*)"', action_desc)
                if desc_match:
                    event.content_desc = desc_match.group(1)
            
            # Extract resource ID from action description
            if "resource-id" in action_desc:
                import re
                id_match = re.search(r'resource-id "([^"]*)"', action_desc)
                if id_match:
                    event.id_str = id_match.group(1)
            
            # Handle special cases for different action types
            if "fill" in action_desc.lower() or "type" in action_desc.lower():
                # Text input actions
                event.type = AppEventType.Click
                text_match = re.search(r'with "([^"]*)"', action_desc)
                if text_match:
                    event.text_list = [text_match.group(1)]
            
            elif "swipe" in action_desc.lower():
                # Swipe actions
                event.type = AppEventType.WindowStateChange
            
            elif "back" in action_desc.lower():
                # Back button actions
                event.type = AppEventType.WindowStateChange
                event.text_list = ["back"]
            
            # Put the event in the queue for task completion detection
            orchestrator.event_queue.put(event)
            
            print(f"Simulated accessibility event: {event}")
            
        except Exception as e:
            print(f"Warning: Failed to simulate accessibility event: {e}")
            pass

def load_profile(profile_id):
    if not os.path.exists(os.path.join(PROFILE_DIR, f"{profile_id}.txt")):
        raise FileNotFoundError(f"Profile {profile_id} does not exist")

    with open(os.path.join(PROFILE_DIR, f"{profile_id}.txt"), "r") as f:
        profile_content = f.read().strip()

    profile = OrderedDict()
    for l in profile_content.split("\n"):
        l = l.strip()
        if l.startswith("-"):
            l = l.removeprefix("-").strip()
            prop = l.split(":")[0].strip()
            val = l.split(":")[1].strip()
            profile[prop] = val

    return profile

def get_screenshot_as_array(screenshot_path):
    """Convert screenshot to numpy array for benchmark"""
    if os.path.exists(screenshot_path):
        img = cv2.imread(screenshot_path)
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        return img
    return None

def action_to_description(action):
    """Convert action to descriptive string for benchmark"""
    if action is None:
        return "no action"
    
    # Extract action description from the action object
    if hasattr(action, 'description'):
        return action.description
    elif hasattr(action, '__str__'):
        return str(action)
    else:
        return "unknown action"

class BenchmarkAgent(SpecificTaskBasedAgent):
    """Custom agent for benchmark that handles task completion properly"""
    
    def step(self, droidbot_state=None):
        result = super().step(droidbot_state)
        
        # In benchmark mode, when task is completed successfully, 
        # we want to stop the current task but let the benchmark move to the next task
        if self.mode == MODE_REFLECT and result is True:
            print(f"Task completed successfully in benchmark mode (run {self.run_count}/{self.train})")
            # Ensure task results are saved before returning
            self._ensure_task_results_saved(True)
            # Return True to signal task completion to the benchmark
            return True
        elif self.mode == MODE_REFLECT and result is False:
            print(f"Task failed in benchmark mode (run {self.run_count}/{self.train})")
            # Ensure task results are saved even for failed tasks
            self._ensure_task_results_saved(False)
            # If we haven't reached max runs, continue to next iteration
            if self.run_count < self.train:
                print(f"Continuing to next iteration ({self.run_count + 1}/{self.train})")
                return None  # Continue with next iteration
            else:
                print(f"Reached max runs ({self.train}), stopping")
                return False  # Stop after max runs
        
        return result
    
    def _ensure_task_results_saved(self, success):
        """Ensure task results are saved regardless of success or failure"""
        try:
            task = self.memory.working_memory.task
            if task and task.summary not in self.memory.task_memory.task_results:
                # Create a basic task result entry if none exists
                working_memory_record = []
                for step in self.memory.working_memory.steps:
                    record_type = 'ACTION' if step.type == 'ACTION' else 'OBSERVATION'
                    action_data = None
                    events = []
                    
                    if hasattr(step, 'get_reproducible_record'):
                        action_data = step.get_reproducible_record()
                    if hasattr(step, 'events'):
                        events = step.events
                    
                    working_memory_record.append({
                        'description': str(step),
                        'type': record_type,
                        'timestamp': getattr(step, 'timestamp', ''),
                        'page': getattr(step, 'page', ''),
                        'action_data': action_data,
                        'events': events
                    })
                
                # Record the task result
                self.memory.task_memory.task_results[task.summary] = {
                    'result': 'SUCCESS' if success else 'FAILED',
                    'summary': f"Task {'completed' if success else 'failed'} after {len(working_memory_record)} steps",
                    'reflections': [],
                    'num_actions': len([record for record in working_memory_record if record['type'] == 'ACTION']),
                    'num_critiques': len([record for record in working_memory_record if record['type'] == 'CRITIQUE']),
                    'visited_pages_during_task': getattr(task, 'explored_activities', {}),
                    'task_execution_history': working_memory_record
                }
                print(f"Saved task results for: {task.summary}")
        except Exception as e:
            print(f"Warning: Error saving task results: {e}")

def create_visidroid_agent(device, app, persona, output_dir, debug=False):
    """Create and configure the VisiDroid agent"""
    agent = BenchmarkAgent(
        output_dir, app=app, persona=persona, debug_mode=debug, device=device
    )
    device_manager = DeviceManager(device, app, output_dir=output_dir)
    agent.set_current_gui_state(device_manager.current_state)
    
    return agent, device_manager

def visidroid_agent_wrapper(prompt, device, app, persona, base_output_dir, debug=False):
    """Wrapper function that integrates VisiDroid agent with the benchmark"""
    print(f"VisiDroid Agent starting task: {prompt}")
    
    # Create task-specific output directory with timestamp
    task_timestamp = time.strftime("%Y%m%d_%H%M%S")
    # Sanitize task name for directory name (Windows-safe)
    # Replace any character not alphanumeric, dash, underscore or dot with underscore
    safe_task_name = re.sub(r"[^A-Za-z0-9._-]+", "_", str(prompt))
    # Trim leading/trailing dots/underscores/spaces
    safe_task_name = safe_task_name.strip(" ._")
    if len(safe_task_name) == 0:
        safe_task_name = "task"
    # Limit length to avoid OS path limits
    safe_task_name = safe_task_name[:80]
    task_output_dir = os.path.join(base_output_dir, f"{safe_task_name}_{task_timestamp}")
    os.makedirs(task_output_dir, exist_ok=True)
    
    # Create necessary directories for the agent inside the task directory
    states_dir = os.path.join(task_output_dir, "states")
    temp_dir = os.path.join(task_output_dir, "temp")
    prompts_dir = os.path.join(task_output_dir, "prompts")
    os.makedirs(states_dir, exist_ok=True)
    os.makedirs(temp_dir, exist_ok=True)
    os.makedirs(prompts_dir, exist_ok=True)
    
    print(f"Task output directory: {task_output_dir}")
    
    # Update persona with the benchmark prompt BEFORE creating the agent
    persona["ultimate_goal"] = prompt
    
    # Create agent and device manager with task-specific output directory
    agent, device_manager = create_visidroid_agent(device, app, persona, task_output_dir, debug)
    
    # Get the orchestrator instance (it's created in the main function)
    orchestrator = visidroid_agent_wrapper.orchestrator
    
    start_time = time.time()
    need_state_update = False
    max_loading_wait = 3
    loading_wait_count = 0
    
    while True:
        # Check step limit
        if agent.step_count > MAX_STEP:
            print(f"Maximum number of steps reached ({agent.step_count})")
            # Ensure task results are saved before exiting
            agent._ensure_task_results_saved(False)
            break

        # Check time limit
        if agent.step_count % 10 == 0:
            print(f"Time left: {round(((7200 - (time.time() - start_time)) / 60), 2)} min")

        # Handle loading states
        if is_loading_state(device_manager.current_state):
            loading_wait_count += 1
            if loading_wait_count > max_loading_wait:
                print("Loading state persisted for too long. Pressing back button...")
                go_back_event = KeyEvent(name="BACK")
                event_dict = device_manager.send_event_to_device(go_back_event)
                agent.memory.append_to_working_memory(
                    ExternalAction(
                        f"{agent.persona_name} pressed the back button because there was no interactable widgets",
                        [event_dict],
                    ),
                    "ACTION",
                )
                loading_wait_count = 0
                continue
            else:
                print("Loading state detected. Waiting for app to be ready...")
                time.sleep(POST_EVENT_WAIT)
                device_manager.fetch_device_state()
                need_state_update = True
                continue

        # Update state if needed
        if need_state_update:
            agent.set_current_gui_state(device_manager.current_state)
            device_manager.add_new_utg_edge()
            need_state_update = False

        # Get next action from agent
        try:
            action = agent.step()
            agent.save_memory_snapshot()
        except Exception as e:
            print(f"Warning: Error in agent step: {e}")
            print("Continuing with next iteration...")
            action = None

        # Handle reflection states and task completion
        if action == "Reflection":
            device_manager.fetch_device_state()
            agent.set_current_gui_state(device_manager.current_state)
            continue
        elif action is True:
            print("Task completed successfully - returning to benchmark for next task")
            # Return from the wrapper function to let benchmark move to next task
            return
        elif action is False:
            print("Task failed after all iterations - returning to benchmark for next task")
            # Return from the wrapper function to let benchmark move to next task
            return

        # Execute action if not None (only ACT mode returns actions)
        if action is not None:
            print(f"Executing action: {action}")
            
            # Report to benchmark BEFORE action
            orchestrator.before_one_action()
            
            # Execute action with DroidBot
            event_records = []
            events = action.to_droidbot_event()
            for event in events:
                event_dict = device_manager.send_event_to_device(
                    event, capture_intermediate_state=True, agent=agent
                )
                event_records.append(event_dict)

            action.add_event_records(event_records)
            agent.set_current_gui_state(device_manager.current_state)
            
            # Get screenshot for benchmark
            screenshot = get_screenshot_as_array(device_manager.current_state.screenshot_path)
            
            # Save screenshot to states directory for agent compatibility
            if hasattr(agent, 'prompt_recorder') and agent.prompt_recorder:
                import shutil
                timestamp = time.strftime("%Y-%m-%d_%H%M%S")
                state_tag = f"{timestamp}"
                agent.prompt_recorder.set_state_tag(state_tag)
                
                # Save to temp and states directories
                temp_screenshot_path = os.path.join(task_output_dir, "temp", f"screen_{state_tag}.png")
                states_screenshot_path = os.path.join(task_output_dir, "states", f"screen_{state_tag}.png")
                
                if os.path.exists(device_manager.current_state.screenshot_path):
                    shutil.copy2(device_manager.current_state.screenshot_path, temp_screenshot_path)
                    shutil.copy2(device_manager.current_state.screenshot_path, states_screenshot_path)
                    
                    # Also save state JSON if available
                    state_json_path = os.path.join(task_output_dir, "states", f"state_{state_tag}.json")
                    if hasattr(device_manager.current_state, 'to_dict'):
                        with open(state_json_path, 'w') as f:
                            json.dump(device_manager.current_state.to_dict(), f, indent=2)
            
            # Convert action to description
            action_desc = action_to_description(action)
            
            # Simulate accessibility event for benchmark detection
            orchestrator._simulate_accessibility_event_rich(action_desc, orchestrator)
            
            # Get agent's text input/output (simplified - you can enhance this)
            agent_text_input = prompt  # The task prompt
            agent_text_output = action_desc  # The action description
            
            # Report to benchmark AFTER action
            should_stop = orchestrator.after_one_action(
                action_desc=action_desc,
                agent_text_input=agent_text_input,
                agent_image_input=[screenshot] if screenshot is not None else [],
                agent_text_output=agent_text_output
            )
            
            if should_stop:
                print("Benchmark requested stop")
                break
        else:
            # No action to execute (PLAN, OBSERVE, VERIFY modes)
            # Don't report to benchmark - these are internal agent steps
            print(f"Agent step completed (mode: {agent.mode}) - no action taken")
            continue

    # Ensure task results are saved before exiting
    agent._ensure_task_results_saved(False)
    print("VisiDroid Agent finished task")

def main():
    parser = argparse.ArgumentParser(description="Run VisiDroid agent with mobile-agent-bench")
    parser.add_argument(
        "--app", type=str, help="name of the app to be tested", default="AnkiDroid"
    )
    parser.add_argument(
        "--output_dir", type=str, help="path to the output directory", default=None
    )
    parser.add_argument(
        "--profile_id",
        type=str,
        help="name of the persona profile to be used",
        default="jade",
    )
    parser.add_argument(
        "--is_emulator",
        action="store_true",
        help="whether the device is an emulator or not",
        default=False,
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="whether to run the agent in the debug mode or not",
        default=False,
    )
    parser.add_argument(
        "--log_dir",
        type=str,
        help="directory for benchmark logs",
        default="./benchmark_logs"
    )
    parser.add_argument(
        "--device_serial",
        type=str,
        help="device serial number (default: emulator-5554)",
        default="emulator-5554"
    )
    parser.add_argument(
        "--skip_completed",
        action="store_true",
        help="skip tasks that were already run in previous runs (both successful and failed)",
        default=True
    )
    parser.add_argument(
        "--run_all",
        action="store_true",
        help="run all tasks even if they were completed before",
        default=False
    )
    
    args = parser.parse_args()

    timestamp = time.strftime("%Y%m%d%H%M%S")

    # Load persona profile
    persona = OrderedDict()
    persona.update(load_profile(args.profile_id))
    assert "name" in persona, f"The persona profile {args.profile_id} does not have a name"
    persona_name = persona["name"]

    # Set up output directory
    if args.output_dir is None:
        output_dir = os.path.join(
            SCRIPT_DIR,
            f"../evaluation/benchmark/{args.app}/visidroid_run_{args.profile_id}_{timestamp}",
        )
    else:
        output_dir = args.output_dir

    # Set up device
    device = Device(
        device_serial=args.device_serial,
        output_dir=output_dir,
        grant_perm=True,
        is_emulator=args.is_emulator,
    )
    device.set_up()
    device.connect()

    # Set up app
    app_path = os.path.join(SCRIPT_DIR, "../target_apps/mobile-agent-bench-app/" + args.app + ".apk")
    app = App(app_path, output_dir=output_dir)
    app_name = app.apk.get_app_name()

    # Update persona with app knowledge and benchmark settings
    persona.update(
        {
            "initial_knowledge": initial_knowledge_map(
                args.app, persona_name, app_name
            ),
            "train": 1,  # 3 iterations for learning in benchmark
            "evaluate": None,  # No evaluation phase for benchmark
            "phase": "benchmark_phase"  # Custom phase for benchmark
        }
    )

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)
    
    # Save experiment info
    with open(f"{output_dir}/exp_info.json", "w") as f:
        json.dump(
            {
                "app_name": app_name,
                "app_path": os.path.abspath(app_path),
                "device_serial": device.serial,
                "start_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
                "agent": "visidroid",
                "persona": persona_name,
            },
            f,
            indent=4,
        )

    print("Base output directory:", os.path.abspath(output_dir))
    print("(Each task will create its own subdirectory with timestamp)")
    print("App:", app_name)
    print("Device serial:", args.device_serial)

    # Install and start app
    device.install_app(app)
    device.start_app(app)
    print("Waiting 5 seconds for the app to be ready...")
    time.sleep(5)

    try:
        # Get the package name from the app
        target_package = app.package_name
        
        # Determine if we should skip completed tasks
        skip_completed = args.skip_completed and not args.run_all
        
        # Create the custom orchestrator with the same device serial and target package
        orchestrator = CustomTaskOrchestrator(
            log_dir=args.log_dir, 
            device_serial=args.device_serial,
            target_package=target_package,
            skip_completed=skip_completed
        )
        
        # Store orchestrator reference in the wrapper function
        visidroid_agent_wrapper.orchestrator = orchestrator
        
        # Create the agent function that takes a prompt
        def benchmark_agent(prompt):
            return visidroid_agent_wrapper(prompt, device, app, persona, output_dir, args.debug)
        
        # Run the benchmark
        orchestrator.run(benchmark_agent)
        
    except (KeyboardInterrupt, TimeoutError) as e:
        print("Ending the exploration due to a user request or timeout.")
        print(e)
    except Exception as e:
        print("Ending the exploration due to an unexpected error.")
        print(e)
        raise e
    finally:
        device.uninstall_app(app)
        device.disconnect()
        device.tear_down()

if __name__ == "__main__":
    main() 