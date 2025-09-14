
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
        if current_app['package'] == "com.simplemobiletools.voicerecorder" and activity_name in current_app['activity']:
            break
        time.sleep(1)
    
    # if the target activity is not launched, raise exception
    current_app = d.app_current()
    if current_app['package'] != "com.simplemobiletools.voicerecorder" or activity_name not in current_app['activity']:
        raise Exception(f"Action precondition cannot be satisfied: %s is not launched" % activity_name)

def go_back_until_inside_app(d, max_backtrack=10):
    for i in range(0, max_backtrack):
        current_app = d.app_current()
        if current_app['package'] == "com.simplemobiletools.voicerecorder":
            break
        d.press("back")
    
    raise Exception(f"Backtrack failed: com.simplemobiletools.voicerecorder is not launched")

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
        'com.simplemobiletools.voicerecorder',
        'com.simplemobiletools.voicerecorder.activities.MainActivity')
device.connect()
driver = device.driver
wait()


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
        task_to_module = {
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
        }
        
        module_name = task_to_module.get('recorder_delete_all', 'recorder_delete_all')
        try:
            mod = importlib.import_module(f"mobile_agent_benchmark.tasks.{module_name}")
            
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
                print(f'Found Task class {bench_task_cls.__name__} for recorder_delete_all')
                
                # Try to connect AndroidViewClient with better error handling
                try:
                    from com.dtmilano.android.viewclient import ViewClient
                    serial = os.environ.get('APP_ANDROID_SERIAL', 'emulator-5554')
                    print(f'Connecting to device {serial} for setup...')
                    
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
                    print(f'ViewClient setup failed: {vc_error}')
                    print('Continuing without setup() - task may not have proper preconditions')
                    
            else:
                print(f'No Task subclass found for recorder_delete_all; skipping setup')
                
        except ImportError as imp_err:
            print(f'Could not import task module {module_name}: {imp_err}')
            print('Continuing without setup() - task may not have proper preconditions')
            
    except Exception as bench_err:
        print(f'Benchmark setup failed: {bench_err}')
        print('Continuing without setup() - task may not have proper preconditions')

except Exception as _setup_err:
    print('Setup() step failed with unexpected error:', _setup_err)
    print('Continuing without setup() - task may not have proper preconditions')

"""
1. Delete all recorded audio
"""

try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.TextView[@text='Player']").click()
    print("Touch on a button that has text 'Player': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has text 'Player': FAILED")

# Expected behaviour: The touch on the "Player" button switched the view from the Recorder to the Player mode, displaying a list of recorded audio files with their details and playback controls, including play/pause, previous, and next buttons.


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.ImageView[@resource-id='com.simplemobiletools.voicerecorder:id/overflow_menu_icon']").click()
    print("Touch on a button that has resource_id 'com.simplemobiletools.voicerecorder:id/overflow_menu_icon': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has resource_id 'com.simplemobiletools.voicerecorder:id/overflow_menu_icon': FAILED")

# Expected behaviour: Tapping the button with the resource_id "com.simplemobiletools.voicerecorder:id/overflow_menu_icon" resulted in the appearance of a menu with options to "Rename," "Share," "Delete," and "Open with."


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.TextView[@text='Delete']").click()
    print("Touch on a button that has text 'Delete': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has text 'Delete': FAILED")

# Expected behaviour: The action of touching the "Delete" button has triggered a confirmation dialog, which now asks if the user is sure they want to move the file "2025_08_26_17_51_48.m4a" into the Recycle Bin, along with options to either skip the Recycle Bin or directly delete the file.


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.Button[@text='Yes' and @resource-id='android:id/button1']").click()
    print("Touch on a button that has text 'Yes': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has text 'Yes': FAILED")

# Expected behaviour: The action of touching the "Yes" button transitioned the screen from a confirmation dialog about moving a file to the Recycle Bin, to a permission request screen asking if the Voice Recorder is allowed to move the audio file to trash. The new screen presents options to either "DENY" or "ALLOW" this permission.


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.Button[@text='ALLOW' and @resource-id='android:id/button1']").click()
    print("Touch on a button that has text 'ALLOW': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has text 'ALLOW': FAILED")

# Expected behaviour: The action of touching the "ALLOW" button closed the permission request screen and transitioned to the main screen of the Voice Recorder app, which displays audio file details and controls for recording and playback.


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.ImageView[@resource-id='com.simplemobiletools.voicerecorder:id/overflow_menu_icon']").click()
    print("Touch on a button that has resource_id 'com.simplemobiletools.voicerecorder:id/overflow_menu_icon': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has resource_id 'com.simplemobiletools.voicerecorder:id/overflow_menu_icon': FAILED")

# Expected behaviour: Tapping the button with the resource_id "com.simplemobiletools.voicerecorder:id/overflow_menu_icon" led to the display of additional options, specifically buttons labeled "Rename," "Share," "Delete," and "Open with," indicating that a context menu or overflow menu has been opened.


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.TextView[@text='Delete']").click()
    print("Touch on a button that has text 'Delete': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has text 'Delete': FAILED")

# Expected behaviour: Tapping the "Delete" button has triggered a confirmation dialog, asking if the user wants to move the file "2025_08_26_17_51_44.m4a" into the Recycle Bin, with options to skip the bin and delete directly, and buttons to confirm or cancel the action.


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.Button[@text='Yes' and @resource-id='android:id/button1']").click()
    print("Touch on a button that has text 'Yes': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has text 'Yes': FAILED")

# Expected behaviour: Touching the "Yes" button transitioned the screen from a confirmation dialog about moving a file to the Recycle Bin to a permission request screen asking if the user allows the Voice Recorder app to move the specified audio file to trash.


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.Button[@text='ALLOW' and @resource-id='android:id/button1']").click()
    print("Touch on a button that has text 'ALLOW': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has text 'ALLOW': FAILED")

# Expected behaviour: The user granted permission for the Voice Recorder app to move an audio file to the trash by touching the "ALLOW" button. As a result, the screen transitioned from a permission request to the main interface of the app, displaying playback controls, a file list, and additional options such as search, settings, and navigation buttons.


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.TextView[@text='Recycle Bin']").click()
    print("Touch on a button that has text 'Recycle Bin': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has text 'Recycle Bin': FAILED")

# Expected behaviour: The user navigated from the "Player" tab to the "Recycle Bin" tab, where they can view a list of deleted audio files, including their details such as filename, duration, date, and size.


try:
    driver.find_element(AppiumBy.XPATH, "//android.widget.ImageView[@resource-id='com.simplemobiletools.voicerecorder:id/overflow_menu_icon']").click()
    print("Touch on a button that has resource_id 'com.simplemobiletools.voicerecorder:id/overflow_menu_icon': SUCCESS")
    wait()
except Exception as e:
    print("Touch on a button that has resource_id 'com.simplemobiletools.voicerecorder:id/overflow_menu_icon': FAILED")

# Expected behaviour: The action of touching the overflow menu icon button resulted in the display of additional options, specifically the "Delete" and "Restore this file" buttons, indicating that actions related to file management are now available.


screenshot_path = "./script_state.png"
driver.get_screenshot_as_file(screenshot_path)
