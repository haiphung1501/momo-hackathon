import sys
import os
import time
import json
import glob
import shutil
import argparse

import pandas as pd
from datetime import datetime
from typing import Dict, Optional, Tuple, Iterable
import csv
import re

# Batch generator for GUI testing scripts from benchmark data
# - Batch mode (recommended):
#   python make_script_v2.py --benchmark_root ../evaluation/benchmark --csv ../evaluation/benchmark/benchmark_report_gt.csv --out_root ../test-script-mobile-agent-bench --keep_timestamp
# - Single-task fallback (legacy mode):
#   python make_script_v2.py --project VoiceRecorder --package_name com.simplemobiletools.voicerecorder --result_dir ../evaluation/data_new/Contacts_26/training_phase/train


def get_widget_identifier(action_data):
    text = None
    content_desc = None
    resource_id = None
    bounds = None

    selector_str = 'd('

    if action_data['target_widget_text'] is not None and len(action_data['target_widget_text']) > 0:
        text = action_data['target_widget_text'].removesuffix('[...]').split('"')[0].split('\n')[0]
        selector_str += f'textStartsWith="{text}"'

    if action_data['target_widget_content_description'] is not None and len(action_data['target_widget_content_description']) > 0:
        content_desc = action_data['target_widget_content_description']
        if selector_str != 'd(':
            selector_str += ', '
        selector_str += f'descriptionMatches=".*{content_desc}"'

    if action_data['target_widget_resource_id'] is not None and len(action_data['target_widget_resource_id']) > 0:
        resource_id = action_data['target_widget_resource_id']
        if selector_str != 'd(':
            selector_str += ', '
        selector_str += f'resourceIdMatches=".*{resource_id}"'

    if selector_str == 'd(' and action_data['target_widget_bounds'] is not None:
        bounds = action_data['target_widget_bounds']
        center_x = (bounds[0][0] + bounds[1][0]) // 2
        center_y = (bounds[0][1] + bounds[1][1]) // 2
        return None, (center_x, center_y)

    return selector_str + ')', None


def get_selector_appium(action_data, event_view):
    text = None
    content_desc = None
    resource_id = None
    bounds = None
#     # device.driver.find_element(AppiumBy.XPATH, "//android.widget.Button[@resource-id=\"com.simplemobiletools.notes.pro:id/new_note\" and @text=\"\" and @content-desc=\"Create a new note\"]").click()
#     time.sleep(1)
#     element = device.driver.find_element(
#         AppiumBy.XPATH, "//android.widget.ImageButton[@resource-id='com.simplemobiletools.contacts.pro:id/fragment_fab' and @text='' and @content-desc='Create new contact']")
#     element.click()
    selector_str = f'//{event_view['class']}['

    if action_data['target_widget_text'] is not None and len(action_data['target_widget_text']) > 0:
        text = action_data['target_widget_text'].removesuffix('[...]').split('"')[0].split('\n')[0]
        selector_str += f"@text='{text}' and "

    if action_data['target_widget_content_description'] is not None and len(action_data['target_widget_content_description']) > 0:
        content_desc = action_data['target_widget_content_description']

        selector_str += f"@content-desc='{content_desc}' and "

    if action_data['target_widget_resource_id'] is not None and len(action_data['target_widget_resource_id']) > 0:
        resource_id = action_data['target_widget_resource_id']
        selector_str += f"@resource-id='{resource_id}'"
    
            
    if selector_str == f'//{event_view['class']}' and action_data['target_widget_bounds'] is not None:
    # FIXME: position-based replay is very unstable (will not work with different screen size)
        bounds = action_data['target_widget_bounds']
        center_x = (bounds[0][0] + bounds[1][0]) // 2
        center_y = (bounds[0][1] + bounds[1][1]) // 2
        return None, (center_x, center_y)
        

    selector_str = selector_str.rstrip(" and ")
    selector_str += "]"
    script = f'driver.find_element(AppiumBy.XPATH, "{selector_str}")'
    
    return script, None


# -------------- Batch helpers --------------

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
    m = re.search(r'_(\d{8}_\d{6})$', name)
    if m:
        return m.group(1)
    return None


def find_task_folders(benchmark_root: str) -> Iterable[Tuple[str, str]]:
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
                exp_data = os.path.join(leaf_path, 'exp_data.json')
                if os.path.isfile(agent_cfg) and os.path.isfile(exp_data):
                    yield leaf_path, run_dir_path


def get_prompt_and_meta(agent_cfg_path: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    try:
        with open(agent_cfg_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        persona = data.get('persona', {})
        prompt = None
        if isinstance(persona, dict):
            prompt = persona.get('ultimate_goal')
            if isinstance(prompt, str):
                prompt = prompt.strip()
        app_name = data.get('app_name')
        package_name = data.get('package_name')
        return prompt, app_name, package_name
    except Exception:
        return None, None, None


def ensure_dir(path: str):
    if not os.path.exists(path):
        os.makedirs(path, exist_ok=True)


def select_entry_activity(agent_cfg_path: str, package_name: str) -> str:
    try:
        with open(agent_cfg_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        activity_map = data.get('activity_name_map') or {}
        # Prefer Splash, then Main, else default to MainActivity
        if isinstance(activity_map, dict):
            for key in ['Splash', 'Main']:
                if key in activity_map and isinstance(activity_map[key], str):
                    return activity_map[key]
    except Exception:
        pass
    return f"{package_name}.activities.MainActivity"


def generate_script_content(exp_data: dict, package_name: str, app_activity: str, task_name: str) -> str:
    task_results = list(exp_data['task_results'].items())

    script_content = f'''
import sys
import time
import uiautomator2 as u2
from appium.webdriver.common.appiumby import AppiumBy
from appium.webdriver.common.touch_action import TouchAction
from device import Device
from config import *

def wait(seconds=3):
    for i in range(0, seconds):
        print("wait 1 second ..")
        time.sleep(1)

def wait_until_activity(d, activity_name, max_wait=30):
    for i in range(0, max_wait):
        current_app = d.app_current()
        if current_app['package'] == "{package_name}" and activity_name in current_app['activity']:
            break
        time.sleep(1)
    
    # if the target activity is not launched, raise exception
    current_app = d.app_current()
    if current_app['package'] != "{package_name}" or activity_name not in current_app['activity']:
        raise Exception(f"Action precondition cannot be satisfied: %s is not launched" % activity_name)

def go_back_until_inside_app(d, max_backtrack=10):
    for i in range(0, max_backtrack):
        current_app = d.app_current()
        if current_app['package'] == "{package_name}":
            break
        d.press("back")
    
    raise Exception(f"Backtrack failed: {package_name} is not launched")

def setup_device(platform, platformVersion, deviceName, appPackage, appActivity):
        device = Device(
            platform=platform,
            platformVersion=platformVersion,
            deviceName=deviceName,
            appPackage=appPackage,
            appActivity=appActivity,
        )
        return device

config = AppConfig()
config.load_from_env()
device = setup_device(
        config.platform,
        config.platformVersion,
        config.deviceName,
        '{package_name}',
        '{app_activity}')
device.connect()
driver = device.driver
wait()

'''

    # Attempt to run mobile-agent-bench setup() before replay
    script_content += f'''
try:
    # Try to run mobile-agent-bench setup() before replay
    import os
    import sys
    import time
    
    # Add mobile-agent-bench src to sys.path
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
    mab_src = os.path.join(repo_root, 'mobile-agent-bench', 'src')
    
    if os.path.isdir(mab_src) and mab_src not in sys.path:
        sys.path.insert(0, mab_src)
    
    try:
        from mobile_agent_benchmark.bench_task import Task as _BenchTask
        import importlib
        
        # Map task names to module names (handle special cases)
        task_to_module = {{
            'calendar_delete_tasks': 'calendar_delete_tasks',
            'contacts_create': 'contacts_create',
            'contacts_delete': 'contacts_delete',
            'contacts_favorite': 'contacts_favorite',
            'contacts_filter': 'contacts_filter',
            'contacts_hide_email': 'contacts_hide_email',
            'contacts_modify': 'contacts_modify',
            'contacts_remove_dialog': 'contacts_remove_dialog',
            'contacts_search': 'contacts_search',
            'contacts_sort': 'contacts_sort',
            'contacts_about': 'contacts_about',
            'gallery_filter_by_images_and_videos': 'gallery_filter_by_images_and_videos',
            'gallery_group_by_file_type': 'gallery_group_by_file_type',
            'gallery_list_view_type': 'gallery_list_view_type',
            'gallery_play_videos_automatically': 'gallery_play_videos_automatically',
            'gallery_remember_playback_position': 'gallery_remember_playback_position',
            'gallery_set_favorite': 'gallery_set_favorite',
            'gallery_set_wallpaper': 'gallery_set_wallpaper',
            'gallery_show_hidden_items': 'gallery_show_hidden_items',
            'gallery_sort_by_size_asc': 'gallery_sort_by_size_asc',
            'gallery_use_24_hour_time_format': 'gallery_use_24_hour_time_format',
            'filemanager_check_file_properties': 'filemanager_check_file_properties',
            'filemanager_check_storage': 'filemanager_check_storage',
            'filemanager_create_new_file': 'filemanager_create_new_file',
            'filemanager_delete_file': 'filemanager_delete_file',
            'filemanager_delete_txt': 'filemanager_delete_txt',
            'filemanager_delete_videos': 'filemanager_delete_videos',
            'filemanager_hide_folder': 'filemanager_hide_folder',
            'filemanager_rename_file': 'filemanager_rename_file',
            'filemanager_search_file': 'filemanager_search_file',
            'filemanager_sort_folder_by_size_desc': 'filemanager_sort_folder_by_size_desc',
            'calendar_create_and_search': 'calendar_create_and_search',
            'calendar_daily_view': 'calendar_daily_view',
            'calendar_laundry': 'calendar_laundry',
            'calendar_new_task': 'calendar_new_task',
            'calendar_next_month': 'calendar_next_month',
            'calendar_open_about': 'calendar_open_about',
            'calendar_search': 'calendar_search',
            'calendar_snooze_time': 'calendar_snooze_time',
            'calendar_start_week': 'calendar_start_week',
            'launcher_add_apps': 'launcher_add_apps',
            'launcher_check_contributor': 'launcher_check_contributor',
            'launcher_hide_app_name': 'launcher_hide_app_name',
            'launcher_open_about_FAQ': 'launcher_open_about_FAQ',
            'launcher_remove_app': 'launcher_remove_app',
            'launcher_rename_app': 'launcher_rename_app',
            'launcher_search_app': 'launcher_search_app',
            'launcher_setting_close_app_when_launching': 'launcher_setting_close_app_when_launching',
            'launcher_sort_by_custom': 'launcher_sort_by_custom',
            'launcher_sort_by_title_desc': 'launcher_sort_by_title_desc',
            'messager_add_block_numbers': 'messager_add_block_numbers',
            'messager_change_font_size': 'messager_change_font_size',
            'messager_check_message_properties': 'messager_check_message_properties',
            'messager_create_conversation_and_check_message_properties': 'messager_create_conversation_and_check_message_properties',
            'messager_create_conversation_and_search': 'messager_create_conversation_and_search',
            'messager_make_conversation_archived': 'messager_make_conversation_archived',
            'messager_search_contacts': 'messager_search_contacts',
            'messager_search_message': 'messager_search_message',
            'messager_show_archived_messages': 'messager_show_archived_messages',
            'messager_start_a_conversation': 'messager_start_a_conversation',
            'music_player_album_sort_by_year': 'music_player_album_sort_by_year',
            'music_player_config_equalizer': 'music_player_config_equalizer',
            'music_player_create_playlist': 'music_player_create_playlist',
            'music_player_create_playlist_and_search': 'music_player_create_playlist_and_search',
            'music_player_create_playlist_and_sort_desc': 'music_player_create_playlist_and_sort_desc',
            'music_player_open_faq': 'music_player_open_faq',
            'music_player_open_settings': 'music_player_open_settings',
            'music_player_playlist_sort_desc': 'music_player_playlist_sort_desc',
            'music_player_rescan_media': 'music_player_rescan_media',
            'music_player_search_playlist': 'music_player_search_playlist',
            'note_add': 'note_add',
            'note_delete': 'note_delete',
            'note_item_checked': 'note_item_checked',
            'note_lock': 'note_lock',
            'note_new_checklist': 'note_new_checklist',
            'note_new_checklist_items': 'note_new_checklist_items',
            'note_open': 'note_open',
            'note_open_about': 'note_open_about',
            'note_rename': 'note_rename',
            'note_search': 'note_search',
            'recorder_bit_rate': 'recorder_bit_rate',
            'recorder_delete': 'recorder_delete',
            'recorder_delete_all': 'recorder_delete_all',
            'recorder_empty_trash': 'recorder_empty_trash',
            'recorder_extension': 'recorder_extension',
            'recorder_recycle_bin': 'recorder_recycle_bin',
            'recorder_recycle_settings': 'recorder_recycle_settings',
            'recorder_rename': 'recorder_rename',
            'recorder_rename_all': 'recorder_rename_all',
            'recorder_theme': 'recorder_theme',
            'calculator_add': 'calculator_add',
            'calculator_convert_length': 'calculator_convert_length',
            'calculator_cube': 'calculator_cube',
            'calculator_divide': 'calculator_divide',
            'calculator_minus': 'calculator_minus',
            'calculator_mixed': 'calculator_mixed',
            'calculator_multiply': 'calculator_multiply',
            'calculator_point': 'calculator_point',
            'calculator_recalculate': 'calculator_recalculate',
            'calculator_square': 'calculator_square'
        }}
        
        module_name = task_to_module.get('{task_name}', '{task_name}')
        try:
            mod = importlib.import_module(f"mobile_agent_benchmark.tasks.{{module_name}}")
            
            # Discover the Task subclass in the module
            bench_task_cls = None
            for attr_name in dir(mod):
                attr = getattr(mod, attr_name)
                try:
                    if isinstance(attr, type) and issubclass(attr, _BenchTask) and attr is not _BenchTask:
                        bench_task_cls = attr
                        break
                except Exception:
                    pass
            
            if bench_task_cls is not None:
                print(f'Found Task class {{bench_task_cls.__name__}} for {task_name}')
                
                # Try to connect AndroidViewClient with better error handling
                try:
                    from com.dtmilano.android.viewclient import ViewClient
                    serial = os.environ.get('APP_ANDROID_SERIAL', 'emulator-5554')
                    print(f'Connecting to device {{serial}} for setup...')
                    
                    # Wait a bit for device to be ready
                    time.sleep(2)
                    
                    device_vc, serialno = ViewClient.connectToDeviceOrExit(serialno=serial)
                    vc = ViewClient(device_vc, serialno)
                    
                    # Try to dump with timeout
                    vc.dump()
                    print('ViewClient connected successfully')
                    
                    # Create task instance and run setup
                    bench_task = bench_task_cls()
                    bench_task.setup(vc)
                    print('Setup() from mobile-agent-bench executed successfully')
                    
                except Exception as vc_error:
                    print(f'ViewClient setup failed: {{vc_error}}')
                    print('Continuing without setup() - task may not have proper preconditions')
                    
            else:
                print(f'No Task subclass found for {task_name}; skipping setup')
                
        except ImportError as imp_err:
            print(f'Could not import task module {{module_name}}: {{imp_err}}')
            print('Continuing without setup() - task may not have proper preconditions')
            
    except Exception as bench_err:
        print(f'Benchmark setup failed: {{bench_err}}')
        print('Continuing without setup() - task may not have proper preconditions')

except Exception as _setup_err:
    print('Setup() step failed with unexpected error:', _setup_err)
    print('Continuing without setup() - task may not have proper preconditions')

'''

    for i, (task, task_result) in enumerate(task_results):
        script_content += f'''"""
{i+1}. {task}
"""
'''
        for entry in task_result['task_execution_history']:
            if entry['type'] == 'ACTION':
                script_content += '''
try:'''
                if entry['action_data'] is not None:
                    if not (entry['action_data']['action_type'] == 'wait' or entry['action_data']['action_type'] == 'key'):
                        selector_str, position = get_selector_appium(entry['action_data'], entry['events'][0]['event']['view'])
                    if entry['action_data']['action_type'] == 'touch':
                        if selector_str is None:
                            script_content += f'''
    action = TouchAction(driver)
    action.tap({position[0]}, {position[1]}).perform()'''
                        else:
                            script_content += f'''
    {selector_str}.click()'''
                    elif entry['action_data']['action_type'] == 'long_touch':
                        if selector_str is None:
                            script_content += f'''
    action = TouchAction(driver)
    action.long_press({position[0]}, {position[1]}).perform()'''
                        else:
                            script_content += f'''
    elem = {selector_str}'''
                            script_content += f'''
    action = TouchAction(driver)
    action.long_press(elem).perform()'''
                    elif entry['action_data']['action_type'] == 'set_text':
                        script_content += f'''
    {selector_str}.send_keys("{entry['action_data']['text'].replace('"', '')}")'''
                    elif entry['action_data']['action_type'] == 'scroll':
                        script_content += f'''
    deviceSize = driver.get_window_size()
    width = deviceSize['width']
    height = deviceSize['height']
    start_x, start_y = width/2, height/2
    end_x, end_y = width/2, height/2
    duration = 500'''
                        if entry['action_data']['direction'] == 'UP':
                            script_content += f'''
    start_y -= height * 2 / 5
    end_y += height * 2 / 5'''
                        elif entry['action_data']['direction'] == 'DOWN':
                            script_content += f'''
    start_y += height * 2 / 5
    end_y -= height * 2 / 5'''
                        elif entry['action_data']['direction'] == 'LEFT':
                            script_content += f'''
    start_x -= width * 2 / 5
    end_x += width * 2 / 5'''
                        elif entry['action_data']['direction'] == 'RIGHT':
                            script_content += f'''
    start_x += width * 2 / 5
    end_x -= width * 2 / 5'''
                        script_content += f'''
    driver.swipe(start_x=start_x, start_y=start_y, end_x=end_x, end_y=end_y, duration=duration)'''
                    elif entry['action_data']['action_type'] == 'key':
                        if entry['action_data']['name'] == 'BACK':
                            script_content += f'''
    driver.back()'''
                    elif entry['action_data']['action_type'] == 'wait':
                        script_content += f'''
    wait()'''
                else:
                    if entry['description'].startswith('Open the app again'):
                        script_content += f'''
    driver.back()'''
                    elif entry['description'].startswith('Press the back button'):
                        script_content += f'''
    driver.back()'''

                cleaned_description = entry['description'].replace('"', "'").replace('\n', ' ').encode('ascii', 'ignore').decode('ascii')
                script_content += f'''
    print("{cleaned_description}: SUCCESS")
    wait()'''
                script_content += f'''
except Exception as e:
    print("{cleaned_description}: FAILED")'''
            elif entry['type'] == 'OBSERVATION':
                script_content += f'''\n
# Expected behaviour: {entry['description']}'''
                script_content += '\n\n'

    script_content += '''
screenshot_path = "./script_state.png"
driver.get_screenshot_as_file(screenshot_path)
'''

    return script_content


def write_config_py(out_dir: str, package_name: str, app_activity: str, platform_version: str = "11", device_name: str = "emulator-5554"):
    content = f"""
from dotenv import load_dotenv
import os


class AppConfig:
    def __init__(self):
        # Default configuration values
        self.platform = 'Android'
        self.platformVersion = "{platform_version}"
        self.deviceName = "{device_name}"
        self.appPackage = "{package_name}"
        self.appActivity = "{app_activity}"

    def load_from_env(self):
        # Load environment variables from .env file
        try:
            load_dotenv()

            # Read from environment variables and update configuration
            self.platform = os.getenv('APP_HOST', self.platform)
            self.platformVersion = os.getenv('APP_PLATFORM_VERSION', self.platformVersion)
            self.deviceName = os.getenv('APP_DEVICE_NAME', self.deviceName)
            self.appPackage = os.getenv('APP_APP_PACKAGE', self.appPackage)
            self.appActivity = os.getenv('APP_APP_ACTIVITY', self.appActivity)

            return True  # Configuration loaded successfully
        except Exception as e:
            return str(e)  # Return the error message
"""
    with open(os.path.join(out_dir, 'config.py'), 'w', encoding='utf-8') as f:
        f.write(content)


def batch_generate(benchmark_root: str, csv_path: str, out_root: str, keep_timestamp: bool):
    mapping = load_prompt_to_taskname_map(csv_path)
    total = 0
    generated = 0

    for task_dir, run_dir in find_task_folders(benchmark_root):
        total += 1
        agent_cfg = os.path.join(task_dir, 'agent_config.json')
        exp_data_file = os.path.join(task_dir, 'exp_data.json')

        prompt, app_name, package_name = get_prompt_and_meta(agent_cfg)
        if not prompt or not app_name or not package_name:
            print(f'[SKIP] Missing meta in {agent_cfg}')
            continue

        task_name = mapping.get(prompt)
        if not task_name:
            print(f'[SKIP] Prompt not found in mapping: {prompt}')
            continue

        leaf_name = os.path.basename(task_dir)
        if keep_timestamp:
            ts = extract_timestamp_suffix(leaf_name)
            if ts:
                task_name_final = f"{task_name}_{ts}"
            else:
                task_name_final = task_name
        else:
            task_name_final = task_name

        with open(exp_data_file, 'r', encoding='utf-8') as f:
            exp_data = json.load(f)

        task_out_dir = os.path.join(out_root, app_name, task_name_final)
        ensure_dir(task_out_dir)

        # Determine entry activity per app
        app_activity = select_entry_activity(agent_cfg, package_name)

        script_content = generate_script_content(exp_data, package_name, app_activity, task_name)

        # Copy configs
        src_dir = "./configs"
        if os.path.isdir(src_dir):
            for item in os.listdir(src_dir):
                src_item = os.path.join(src_dir, item)
                dest_item = os.path.join(task_out_dir, item)
                if os.path.isdir(src_item):
                    shutil.copytree(src_item, dest_item, dirs_exist_ok=True)
                else:
                    shutil.copy2(src_item, dest_item)

        # Overwrite config.py with app-specific values (platform 11)
        write_config_py(task_out_dir, package_name, app_activity, platform_version="11")

        with open(os.path.join(task_out_dir, 'replay.py'), 'w', encoding='utf-8') as f:
            f.write(script_content)

        print(f'[OK] Generated {os.path.join(app_name, task_name_final, "replay.py")}')
        generated += 1

    print(f'Done. Found: {total}, Generated: {generated}, Skipped: {total - generated}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Make GUI testing scripts from benchmark data (batch mode) or single task (fallback)')
    # Batch mode
    parser.add_argument('--benchmark_root', type=str, help='Path to evaluation/benchmark directory')
    parser.add_argument('--csv', type=str, help='Path to benchmark_report_gt.csv')
    parser.add_argument('--out_root', type=str, help='Output root directory, e.g., ../test-script-mobile-agent-bench')
    parser.add_argument('--keep_timestamp', action='store_true', help='Keep original timestamp suffix in task folder name')

    # Single-task fallback (legacy)
    parser.add_argument('--result_dir', type=str, help='Result directory')
    parser.add_argument('--package_name', type=str, help='App package name (ex. org.odk.collect.android)')
    parser.add_argument('--project', type=str, help='Project name')

    args = parser.parse_args()

    # Prefer batch mode if parameters are provided
    if args.benchmark_root and args.csv and args.out_root:
        batch_generate(args.benchmark_root, args.csv, args.out_root, args.keep_timestamp)
        sys.exit(0)

    # Legacy single-task behavior (unchanged)
    result_path = args.result_dir
    target_project = args.project
    package_name = args.package_name

    if not (result_path and target_project and package_name):
        print('Error: Provide either batch mode args (--benchmark_root, --csv, --out_root) or legacy single-task args (--result_dir, --package_name, --project).')
        sys.exit(1)

    state_str_to_screenshot_path = {}
    for state_file in glob.glob(os.path.join(result_path, 'states', '*.json')):
        with open(state_file, 'r') as f:
            state_data = json.load(f)
            state_str = state_data['state_str']
            screenshot_path = 'file://' + str(os.path.abspath(os.path.join(result_path, 'states', f'screen_{state_data["tag"]}.png')))
            state_str_to_screenshot_path[state_str] = screenshot_path
    exp_data_file = os.path.join(result_path, 'exp_data.json')

    with open(exp_data_file, 'r') as f:
        exp_data = json.load(f)

    task_results = list(exp_data['task_results'].items())

    if len(task_results) == 0:
        print('No task results...')
        exit(0)
    
    if os.path.exists(f'../gen_tests/{target_project}/'):
        shutil.rmtree(f'../gen_tests/{target_project}/')
    os.makedirs(f'../gen_tests/{target_project}/')
    
    # Legacy mode: we don't know activity mapping; default to MainActivity
    app_activity = f"{package_name}.activities.MainActivity"
    script_content = generate_script_content(exp_data, package_name, app_activity, target_project)

    src_dir = "./configs"

    for item in os.listdir(src_dir):
        src_item = os.path.join(src_dir, item)
        dest_item = os.path.join('../gen_tests', target_project, item)
        if os.path.isdir(src_item):
            shutil.copytree(src_item, dest_item, dirs_exist_ok=True)
            print(f'Copied directory {src_item} to {dest_item}')
        else:
            shutil.copy2(src_item, dest_item)
            print(f'Copied file {src_item} to {dest_item}')

    with open(os.path.join('../gen_tests', target_project, f'replay.py'), 'w') as f:
        f.write(script_content)

    # Also generate a config.py with platform 11 in legacy mode
    ensure_dir(os.path.join('../gen_tests', target_project))
    write_config_py(os.path.join('../gen_tests', target_project), package_name, app_activity, platform_version="11")






