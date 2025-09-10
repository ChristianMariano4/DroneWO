"""
───────────────────────────────────────────────────────────────
Gesture-Based Drone Control System

This script handles real-time drone control using gesture-based
inputs and vision recognition. It supports:\n
- BASIC mode (takeoff, land, record/start trajectory)\n
- FUNCTIONAL mode (search object during flight, take photo)\n
- MJPEG video streaming via Flask\n
- Dynamic gesture-to-trajectory mapping and executio\n
───────────────────────────────────────────────────────────────
"""


from enum import Enum
import io
import json
import math
from multiprocessing import Queue
from queue import Empty
import threading
import time
import os
from pynput import keyboard
import cv2
import numpy as np
import src.controller.utils.general_utils as general_utils
from src.controller.utils.gestures import Actions, Gestures, GesturesMapping
from src.controller.interfaces.robot_wrapper import RobotWrapper
import src.controller.utils.generate_trajectory as generate_trajectory
import src.controller.utils.general_utils as utils
from PIL import Image

TRAJECTORY_WITH_CHECKPOINTS = True

# ─────────────────────── FLIGHT MODES ───────────────────────

class FlightState(Enum):
    BASIC_COMMANDS = 1      # Takeoff, land, record/start trajectory
    FUNCTION_LEVEL = 2      # Search object, take photo
    BUSY = 3                # Executing current task, ignore commands

# ─────────────────────── IMAGE PROCESSING ───────────────────────

def adjust_exposure(img, alpha=1.0, beta=0):
    """Adjust image exposure using contrast (alpha) and brightness (beta)."""
    return cv2.convertScaleAbs(img, alpha=alpha, beta=beta)

def sharpen_image(img):
    """Apply a sharpening kernel to enhance image edges."""
    # Define a sharpening kernel
    kernel = np.array([[0, -1, 0],
                       [-1, 5, -1],
                       [0, -1, 0]])
    
    return cv2.filter2D(img, -1, kernel)

# ─────────────────────── KEYBOARD HANDLER ───────────────────────

def on_press(drone: RobotWrapper, key):
        """Stops the drone execution loop when 'w' is pressed."""
        try:
            if key.char == 'w':
                print("You pressed 'w'. The loop has ended.")
                drone.set_running(False)
                return False 
        except AttributeError:
            pass

# ─────────────────────── MJPEG STREAMING ───────────────────────

def start_mjpeg_server(drone: RobotWrapper, port=5000):
    """
    Launch a Flask server that streams live MJPEG frames from the drone.

    :param drone: Instance of RobotWrapper.
    :param port: Port to launch the Flask server.
    """
    from flask import Flask, Response

    app = Flask(__name__)
    reader = drone.get_frame_reader()

    def mjpeg_generator():
        while True:
            frame = reader.frame
            if frame is None:
                time.sleep(0.02)
                continue
            rgb = frame[..., ::-1]
            img = Image.fromarray(rgb)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
            jpg = buf.getvalue()
            yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n")
            time.sleep(1 / 30)

    @app.route("/")
    def root():
        return "<h2>Tello live feed</h2><img src='/video_feed' width='640'>"

    @app.route("/video_feed")
    def video_feed():
        return Response(mjpeg_generator(), mimetype="multipart/x-mixed-replace; boundary=frame")

    def run_flask():
        print(f"[Web] MJPEG server started on http://localhost:{port}/video_feed")
        app.run(host="0.0.0.0", port=port, threaded=True)

    threading.Thread(target=run_flask, daemon=True).start()

# ─────────────────────── GESTURE COMMAND HANDLERS ───────────────────────

def emit_sound(drone: RobotWrapper, value = 6):
    drone.sound_effect(value)


# Mapping from object to point
object_to_point_relative = {}

def _save_points_relative():
    """Salva il mapping gesture -> traiettoria su file JSON."""
    global object_to_point_relative
    with open(utils.OBJ_TO_POINT_FILE_RELATIVE, "w") as f:
        json.dump(object_to_point_relative, f)

def _load_points_relative():
    """Carica il mapping gesture -> traiettoria da file JSON, se esiste."""
    global object_to_point_relative
    if os.path.exists(utils.OBJ_TO_POINT_FILE_RELATIVE):
        with open(utils.OBJ_TO_POINT_FILE_RELATIVE, "r") as f:
            object_to_point_relative = json.load(f)
    else:
        object_to_point_relative = {}

def handle_basic_commands(drone: RobotWrapper, result_gesture_queue: Queue, result_object_queue: Queue, obj_detection_event, gesture_command: Gestures=Gestures.NONE, object_command: str = None):
    """
    Handle gestures in BASIC_COMMANDS mode.

    Commands supported:
    - TAKE_OFF
    - LAND
    - RECORD_TRAJECTORY
    - START_TRAJECTORY
    - VICTORY
    """

    # if no gesture is passed as argument, then it means we are in a case of object-action mapping
    # if gesture_command != Gestures.NONE:
    #     translated_command = GesturesMapping.basic_translate_gesture(gesture_command)
    # elif object_command != None:
    #     translated_command = GesturesMapping.basic_translate_object(object_command)
    # else:
    #     return



    global object_to_point_relative
    if not object_to_point_relative:
        _load_points_relative()
    
    translated_command = GesturesMapping.basic_translate_gesture(gesture_command)


    if translated_command == Actions.TAKE_OFF:
        print('[BASIC_COMMANDS] Takeoff command received')
        if drone.get_move_enable():
            drone.takeoff(0.8, 4.5) # call drone method
        time.sleep(4.5)
        drone.set_is_flying(True)

    elif translated_command == Actions.LAND:
        print('[BASIC_COMMANDS] Land command received')
        if drone.get_move_enable():
            drone.land(0.0, 4.5)  # call drone method
        time.sleep(4.5)
        drone.set_is_flying(False)

    elif translated_command == Actions.RECORD_TRAJECTORY:
        # print('[BASIC_COMMANDS] Record trajectory command received')
        # print('Waiting for 1 parameter (gesture to associate to this new trajectory)...')
        # try:
        #     #read new gesture to associate
        #     emit_sound(drone)

        #     ### OLD: mapping trajectory to gesture
        #     # timeout_duration = 5
        #     # start_time = time.time()
        #     # new_traj_gesture = result_gesture_queue.get(timeout=timeout_duration)
        #     # while (new_traj_gesture == Gestures.POINTING_UP or new_traj_gesture == Gestures.NONE or new_traj_gesture == Gestures.I_LOVE_YOU): #new gesture must be different than the command that takes it as parameter.
        #     #     elapsed_time = time.time() - start_time
        #     #     if elapsed_time > timeout_duration:
        #     #         print("Gesture selection timed out!")
        #     #         drone.no_motion()
        #     #         new_traj_gesture = None
        #     #         return
        #     #     new_traj_gesture = result_gesture_queue.get(timeout=timeout_duration - elapsed_time)

        #     print("Insert as parameter the object to be mapped to")
        #     param_value = 3
        #     drone.sound_effect(param_value)
        #     time.sleep(1.0)
        #     drone.sound_effect(param_value)
        #     time.sleep(1.0)
        #     param_value = 6
        #     drone.sound_effect(param_value)
        #     print(result_object_queue.qsize())
        #     obj_detection_event.set()
        #     print('Show the object to the camera... You have 3 seconds')
        #     time.sleep(3) #the object must be show to the camera in 3 seconds.
        #     obj_detection_event.clear()
        #     print(result_object_queue.qsize())
        #     detected_object_list = []
        #     if result_object_queue.empty():
        #         print('No object detected.')
        #         # emit_sound(1) TODO
        #         return
        #     else:
        #         while not result_object_queue.empty():
        #             detected_object_list.append(result_object_queue.get_nowait())

        #         print(f'Number of object detected in the 2s interval : {result_object_queue.qsize()}')
        #         selected_object = None
        #         min_distance = float('inf')

        #         for detected_object in detected_object_list:
        #             # Calculate the center of the bounding box
        #             bbox_origin_x = detected_object.bounding_box.origin_x
        #             bbox_origin_y = detected_object.bounding_box.origin_y
        #             bbox_width = detected_object.bounding_box.width
        #             bbox_height = detected_object.bounding_box.height
                    
        #             center_bbox_x = bbox_origin_x + bbox_width / 2
        #             center_bbox_y = bbox_origin_y + bbox_height / 2

        #             # calculate distance from the center of the screen
        #             distance = math.sqrt((center_bbox_x - drone.get_CENTER_SCREEN_X()) ** 2 + (center_bbox_y - drone.get_CENTER_SCREEN_Y()) ** 2)
        #             object_name = detected_object.categories[0].category_name
        #             print(f'Object {object_name}: Distance from the center: {distance}')

        #             # Check if this object is the closer to the center respect to the others
        #             if distance < min_distance:
        #                 min_distance = distance
        #                 selected_object = detected_object

        #     emit_sound(drone)
        #     #record new trajectory
        #     if selected_object:
        #         dataTraj = []
        #         print(f'New trajectory will be associated with this gesture: {object_name}')
                
        #         if drone.get_move_enable() and drone.get_is_flying():
        #             drone.land(height=0.0, duration=4.5)
        #             drone.set_is_flying(False)
        #             time.sleep(6.0)
        #         recDuration_s = 15
        #         drone.create_new_trajectory(object_name, recDuration_s) # call drone method
        #     else:
        #         print('No object received')
        #         drone.no_motion(duration=0.4)
            
        # except Empty:
        #     print("No gesture received in the given timeout period.")
        #     drone.no_motion(duration=0.4)

        # time.sleep(3.0)

        emit_sound(drone)

        print("Insert as parameter the object")
        param_value = 3
        drone.sound_effect(param_value)
        time.sleep(1.0)
        drone.sound_effect(param_value)
        time.sleep(1.0)
        param_value = 6
        drone.sound_effect(param_value)
        print(result_object_queue.qsize())
        obj_detection_event.set()
        print('Show the object to the camera... You have 3 seconds')
        time.sleep(3) #the object must be show to the camera in 2 seconds.
        obj_detection_event.clear()
        print(result_object_queue.qsize())
        detected_object_list = []
        if result_object_queue.empty():
            print('No object detected.')
            # emit_sound(1) TODO
            return
        else:
            while not result_object_queue.empty():
                detected_object_list.append(result_object_queue.get_nowait())

            print(f'Number of object detected in the 2s interval : {result_object_queue.qsize()}')
            selected_object = None
            min_distance = float('inf')

            for detected_object in detected_object_list:
                # Calculate the center of the bounding box
                bbox_origin_x = detected_object.bounding_box.origin_x
                bbox_origin_y = detected_object.bounding_box.origin_y
                bbox_width = detected_object.bounding_box.width
                bbox_height = detected_object.bounding_box.height
                
                center_bbox_x = bbox_origin_x + bbox_width / 2
                center_bbox_y = bbox_origin_y + bbox_height / 2

                # calculate distance from the center of the screen
                distance = math.sqrt((center_bbox_x - drone.get_CENTER_SCREEN_X()) ** 2 + (center_bbox_y - drone.get_CENTER_SCREEN_Y()) ** 2)
                object_name = detected_object.categories[0].category_name
                print(f'Object {object_name}: Distance from the center: {distance}')

                # Check if this object is the closer to the center respect to the others
                if distance < min_distance:
                    min_distance = distance
                    selected_object = detected_object

            if selected_object:
                from cflib.crazyflie.log import LogConfig
                from cflib.crazyflie.syncLogger import SyncLogger


                lg_stab = LogConfig(name='Stabilizer', period_in_ms=500)
                for v in ['x', 'y', 'z', 'yaw']:
                    lg_stab.add_variable(f'stateEstimate.{v}', 'float')

                with SyncLogger(drone.get_scf(), lg_stab) as logger:
                    for log_entry in logger:
                        _, data, _ = log_entry
                        point = {
                            'x': data['stateEstimate.x'],
                            'y': data['stateEstimate.y'],
                            'z': data['stateEstimate.z'],
                            'yaw': data['stateEstimate.yaw']
                        }
                        # aggiunere point al dizionario e poi uscire dalla funzione
                        object_to_point_relative.update({object_name: point})
                        _save_points_relative()
                        return # esce subito dopo il primo campione

    elif translated_command == Actions.START_TRAJECTORY:
        # emit_sound(drone)
        # print('[BASIC_COMMANDS] Start trajectory command received')
        # print('Waiting for some parameters (the trajectory you want to run)...')
        # try:
        ### OLD: gestures mapped to traj
        #     #read new gesture to associate
        #     timeout_duration = 5
        #     start_time = time.time()
        #     selected_traj_gesture = result_gesture_queue.get(timeout=timeout_duration)
        #     while (selected_traj_gesture == Gestures.I_LOVE_YOU or selected_traj_gesture == Gestures.NONE): #new gesture must be different than the command that takes it as parameter.
        #         elapsed_time = time.time() - start_time
        #         if elapsed_time > timeout_duration:
        #             print("Trajectory selection timed out!")
        #             selected_traj_gesture = None
        #             break
        #         selected_traj_gesture = result_gesture_queue.get(timeout=timeout_duration - elapsed_time)
        #     print(f'Gesture: {selected_traj_gesture} received. Looking if corresponding trajectory exists')
        #     emit_sound(drone)
        #     time.sleep(1)

        #     if selected_traj_gesture in drone.get_gesture_trajectory_mapping():
        #         emit_sound(drone, 3)
        #         duration = drone.start_trajectory(selected_traj_gesture) # call drone method
        #         time.sleep(duration)
        #     else:
        #         print('Invalid gesture. No corresponding trajectory associated')
        #         drone.no_motion(duration=0.4)
        # except Empty:
        #     print("No gesture received in the given timeout period.")
        #     drone.no_motion(duration=0.4)

        #     print("Insert as parameter the object to be mapped to")
        #     param_value = 3
        #     drone.sound_effect(param_value)
        #     time.sleep(1.0)
        #     drone.sound_effect(param_value)
        #     time.sleep(1.0)
        #     param_value = 6
        #     drone.sound_effect(param_value)
        #     print(result_object_queue.qsize())
        #     obj_detection_event.set()
        #     print('Show the object to the camera... You have 15 seconds')
        #     time.sleep(3) #the object must be show to the camera in 2 seconds.
        #     obj_detection_event.clear()
        #     print(result_object_queue.qsize())
        #     detected_object_list = []
        #     detected_object_name_list = []
        #     if result_object_queue.empty():
        #         print('No object detected.')
        #         # emit_sound(1) TODO
        #         return
        #     else:
        #         while not result_object_queue.empty():
        #             detected_object_list.append(result_object_queue.get_nowait())

        #         print(f'Number of object detected in the 2s interval : {result_object_queue.qsize()}')
        #         selected_object = None
        #         min_distance = float('inf')

        #         for detected_object in detected_object_list:
                    
        #             # Calculate the center of the bounding box
        #             bbox_origin_x = detected_object.bounding_box.origin_x
        #             bbox_origin_y = detected_object.bounding_box.origin_y
        #             bbox_width = detected_object.bounding_box.width
        #             bbox_height = detected_object.bounding_box.height
                    
        #             center_bbox_x = bbox_origin_x + bbox_width / 2
        #             center_bbox_y = bbox_origin_y + bbox_height / 2

        #             # calculate distance from the center of the screen
        #             distance = math.sqrt((center_bbox_x - drone.get_CENTER_SCREEN_X()) ** 2 + (center_bbox_y - drone.get_CENTER_SCREEN_Y()) ** 2)
        #             object_name = detected_object.categories[0].category_name
        #             print(f'Object {object_name}: Distance from the center: {distance}')

        #             # Check if this object is the closer to the center respect to the others
        #             if distance < min_distance:
        #                 min_distance = distance
        #                 selected_object = detected_object

        #     # detected_sequence = []
        #     # last_object = None

        #     # for obj in detected_object_list:  # detection_stream = your system's outputs
        #     #     object_name = obj.categories[0].category_name
        #     #     if object_name != last_object:
        #     #         print("Inside if")
        #     #         if object_name in drone.get_gesture_trajectory_mapping():
        #     #             detected_sequence.append(object_name)
        #     #             last_object = object_name
        #     #         else:
        #     #             emit_sound(drone, 7)
        #     #             return

        #     if object_name in drone.get_gesture_trajectory_mapping():
        #         emit_sound(drone, 3)
        #         duration = drone.start_trajectory(object_name) # call drone method
        #         time.sleep(duration)
        #     # else:
        #     #     print('Invalid gesture. No corresponding trajectory associated')
        #     #     drone.no_motion(duration=0.4)
            
        # except Empty:
        #     print("No gesture received in the given timeout period.")
        #     drone.no_motion(duration=0.4)

        emit_sound(drone)

        print("Insert as parameter the object")
        param_value = 3
        drone.sound_effect(param_value)
        time.sleep(1.0)
        drone.sound_effect(param_value)
        time.sleep(1.0)
        param_value = 6
        drone.sound_effect(param_value)
        print(result_object_queue.qsize())
        obj_detection_event.set()
        print('Show the object to the camera... You have 60 seconds')
        time.sleep(40) #the object must be show to the camera in 15 seconds.
        obj_detection_event.clear()
        print(result_object_queue.qsize())
        detected_object_list = []
        if result_object_queue.empty():
            print('No object detected.')
            # emit_sound(1) TODO
            return
        else:
            while not result_object_queue.empty():
                detected_object_list.append(result_object_queue.get_nowait())

            print(f'Number of object detected in the 15s interval : {result_object_queue.qsize()}')
            # selected_object = None
            # min_distance = float('inf')

            # for detected_object in detected_object_list:
            #     # Calculate the center of the bounding box
            #     bbox_origin_x = detected_object.bounding_box.origin_x
            #     bbox_origin_y = detected_object.bounding_box.origin_y
            #     bbox_width = detected_object.bounding_box.width
            #     bbox_height = detected_object.bounding_box.height
                
            #     center_bbox_x = bbox_origin_x + bbox_width / 2
            #     center_bbox_y = bbox_origin_y + bbox_height / 2

            #     # calculate distance from the center of the screen
            #     distance = math.sqrt((center_bbox_x - drone.get_CENTER_SCREEN_X()) ** 2 + (center_bbox_y - drone.get_CENTER_SCREEN_Y()) ** 2)
            #     object_name = detected_object.categories[0].category_name
            #     print(f'Object {object_name}: Distance from the center: {distance}')

            #     # Check if this object is the closer to the center respect to the others
            #     if distance < min_distance:
            #         min_distance = distance
            #         selected_object = detected_object

            detected_sequence = []
            last_object = None

            for obj in detected_object_list:  # detection_stream = your system's outputs
                object_name = obj.categories[0].category_name
                if object_name != last_object:
                    print("Inside if")
                    if object_name in object_to_point_relative.keys():
                        print(f"object {object_name} appended")
                        detected_sequence.append(object_name)
                        last_object = object_name
                    else:
                        emit_sound(drone, 7)
                        print(f"object {object_name} not mapped to any point")

            # if object_name in drone.get_gesture_trajectory_mapping():
            #     emit_sound(drone, 3)
            #     duration = drone.start_trajectory(object_name) # call drone method
            #     time.sleep(duration)
            # else:
            #     print('Invalid gesture. No corresponding trajectory associated')
            #     drone.no_motion(duration=0.4)


            for object_name in detected_sequence:
                point = object_to_point_relative.get(object_name)
                if point:
                    drone.go_to(point.get('x'), point.get('y'), point.get('z'), 0, 1.0, False)
                    time.sleep(3)
                else:
                    print(f"No point defined for {object_name} object")

    elif translated_command == Actions.VICTORY:
        print('[BASIC_COMMANDS] Victory gesture received')
        # Add custom logic for victory gesture (✌️)
        drone.sound_effect(4)
        drone.victory_motion()
        time.sleep(3)

    # elif translated_command == Actions.DEFINE_OBJ_ACTION_MAPPING:
    #     _define_obj_action_mapping(drone, gesture_command, result_gesture_queue, result_object_queue, obj_detection_event, FlightState.BASIC_COMMANDS)

    elif translated_command == Actions.NOT_DEFINED:
        print('[BASIC MODE] A command not defined yet')
        # Implement custom actions specific to BASIC_LEVEL
        #time.sleep(10.0)


# Mapping from object to point
object_to_point = {}

def _save_points():
    """Salva il mapping gesture -> traiettoria su file JSON."""
    global object_to_point
    with open(utils.OBJ_TO_POINT_FILE, "w") as f:
        json.dump(object_to_point, f)

def _load_points():
    """Carica il mapping gesture -> traiettoria da file JSON, se esiste."""
    global object_to_point
    if os.path.exists(utils.OBJ_TO_POINT_FILE):
        with open(utils.OBJ_TO_POINT_FILE, "r") as f:
            object_to_point = json.load(f)
    else:
        object_to_point = {}


def handle_function_level_commands(drone: RobotWrapper, result_gesture_queue, result_object_queue, obj_detection_event,  gesture_command: Gestures = None, object_command: str = None):
    """
    Handle gestures in FUNCTION_LEVEL mode.

    Commands supported:
    - SEARCH_TRAJECTORY (run trajectory and interrupt on object detection)
    - TAKE_PHOTO (run predefined gesture trajectory)
    """
    # if no gesture is passed as argument, then it means we are in a case of object-action mapping
    # if gesture_command != Gestures.NONE:
    #     translated_command = GesturesMapping.function_translate_gesture(gesture_command)
    # elif object_command != None:
    #     translated_command = GesturesMapping.function_translate_object(object_command)
    # else:
    #     return
    
    translated_command = GesturesMapping.function_translate_gesture(gesture_command)

    global object_to_point
    if not object_to_point:
        _load_points()

    if translated_command == Actions.SEARCH_TRAJECTORY:
        print('[FUNCTION MODE] Searching trajectory...')
        # Implement search trajectory logic
        print('Waiting for parameters...')
        params = []
        # Parameter 1 - gesture. Note: it must be in the dictionary of gesture-traj already recorded
        print('waiting for param1')
        time.sleep(1.0)
        param_value = 3
        drone.sound_effect(param_value)
        time.sleep(1.0)
        drone.sound_effect(param_value)
        time.sleep(1.0)
        param_value = 6
        drone.sound_effect(param_value)
        last = Gestures.NONE
        t = time.time()
        while not result_gesture_queue.empty():
            last = result_gesture_queue.get_nowait()
        print(time.time()-t)
        selected_traj = None
        if last != Gestures.NONE and last != Gestures.I_LOVE_YOU and last != Gestures.POINTING_UP:
            if last in drone.get_gesture_trajectory_mapping():
                print(f'Successfully selected {last} gesture. The corresponding trajectory exists.')
                selected_traj = drone.get_trajectory(last)
                params.append(last)
            else:
                print('The Gesture set as param1 has no correponding trajectory recorded')
                drone.no_motion()
                return
        else:
            print('Invalid gesture (it cannot be: None, ILoveYou, Pointing_Up)')
            return       
        
        time.sleep(1.0)

        # Parameter 2. Note: if you are here, then the param1 is valid
        print('Waiting for param2')
        param_value = 3
        drone.sound_effect(param_value)
        time.sleep(1.0)
        drone.sound_effect(param_value)
        time.sleep(1.0)
        param_value = 6
        drone.sound_effect(param_value)
        print(result_object_queue.qsize())
        obj_detection_event.set()
        print('Show the object to the camera... You have 10 seconds')
        time.sleep(10) #the object must be show to the camera in 2 seconds.
        obj_detection_event.clear()
        print(result_object_queue.qsize())
        detected_object_list = []
        if result_object_queue.empty():
            print('No object detected.')
            drone.no_motion()
            return
        else:
            while not result_object_queue.empty():
                detected_object_list.append(result_object_queue.get_nowait())

            print(f'Number of object detected in the 2s interval : {result_object_queue.qsize()}')
            selected_object = None
            min_distance = float('inf')

            for detected_object in detected_object_list:
                # Calculate the center of the bounding box
                bbox_origin_x = detected_object.bounding_box.origin_x
                bbox_origin_y = detected_object.bounding_box.origin_y
                bbox_width = detected_object.bounding_box.width
                bbox_height = detected_object.bounding_box.height
                
                center_bbox_x = bbox_origin_x + bbox_width / 2
                center_bbox_y = bbox_origin_y + bbox_height / 2

                # calculate distance from the center of the screen
                distance = math.sqrt((center_bbox_x - drone.get_CENTER_SCREEN_X()) ** 2 + (center_bbox_y - drone.get_CENTER_SCREEN_Y()) ** 2)
                print(f'Object {detected_object.categories[0].category_name}: Distance from the center: {distance}')

                # Check if this object is the closer to the center respect to the others
                if distance < min_distance:
                    min_distance = distance
                    selected_object = detected_object

            if selected_object:
                if TRAJECTORY_WITH_CHECKPOINTS:
                    print(f'Selected object is the one closest to the center: {selected_object.categories[0].category_name}')
                    print(f'Bounding box: x={selected_object.bounding_box.origin_x}, y={selected_object.bounding_box.origin_y}, width={selected_object.bounding_box.width}, height={selected_object.bounding_box.height}')
                    obj_to_find = selected_object.categories[0].category_name
                    params.append(obj_to_find)
                    print(f'Executing the action SearchTraj({params})')
                    time.sleep(1.0)
                    param_value = 3
                    drone.sound_effect(param_value)
                    time.sleep(1.0)
                    drone.sound_effect(param_value)
                    time.sleep(1.0)
                    param_value = 6
                    drone.sound_effect(param_value)
                    duration = drone.start_trajectory_with_checkpoints(gesture=params[0], result_object_queue=result_object_queue, obj_to_find=params[1], obj_detection_event=obj_detection_event) # call drone method to start trajectory with checkpoints
                    time.sleep(4.0)
                else:
                    print(f'Selected object is the one closest to the center: {selected_object.categories[0].category_name}')
                    print(f'Bounding box: x={selected_object.bounding_box.origin_x}, y={selected_object.bounding_box.origin_y}, width={selected_object.bounding_box.width}, height={selected_object.bounding_box.height}')
                    obj_to_find = selected_object.categories[0].category_name
                    params.append(obj_to_find)
                    print(f'Executing the action SearchTraj({params})')
                    time.sleep(1.0)
                    param_value = 3
                    drone.sound_effect(param_value)
                    time.sleep(1.0)
                    drone.sound_effect(param_value)
                    time.sleep(1.0)
                    param_value = 6
                    drone.sound_effect(param_value)
                    duration = drone.start_trajectory(params[0]) # call drone method to start trajectory
                    time.sleep(4.0)
                    
                    timeout_duration = duration
                    start_time = time.time()
                    obj_detection_event.set()
                    obj_found = False
                    while (time.time()-start_time) < timeout_duration and not obj_found:
                        if not result_object_queue.empty():
                            detection= result_object_queue.get(timeout_duration - (time.time()- start_time)) #TODO check again this parameters/ maybe also get_nowait works
                            detected_obj = detection.categories[0].category_name
                            print(f'Found this object: {detected_obj}')
                            if detected_obj == obj_to_find:
                                obj_found = True
                                print(f'Object you were looking for: {obj_to_find} found. Interrupting the trajectory')
                                if drone.move_enable:
                                    drone.go_to(x=0.0, y=0.0, z=0.8, yaw=0.0, duration=4.0)
                                time.sleep(4.0)
                                drone.victory_motion()
                                break
                    if not obj_found:
                        if drone.move_enable:
                            drone.go_to(x=0.0, y=0.0, z=0.8, yaw=0.0, duration=4.0)
                            time.sleep(4.0)
                        print(f'Obj {obj_to_find} not found in the whole trajectory')
                        drone.no_motion()

            else: # It should not go inside here, because at this point at least 1 object must be selected.
                print('No object was selected. Shouldn t see this print')
                drone.no_motion()
                return

    elif translated_command == Actions.TAKE_PHOTO:
        print('[FUNCTION MODE] take_photo command received')
        # Implement take_photo logic
        print('Waiting for parameters...')
        params = []
        #parameter 1 - gesture. note: it must be in the dictionary of gesture-traj already recorded
        print('waiting for param1')
        time.sleep(1.0)
        param_value = 3
        drone.sound_effect(param_value)
        time.sleep(1.0)
        drone.sound_effect(param_value)
        time.sleep(1.0)
        param_value = 6
        drone.sound_effect(param_value)
        last = Gestures.NONE
        t = time.time()
        while not result_gesture_queue.empty():
            last = result_gesture_queue.get_nowait()
        print(time.time()-t)
        selected_traj = None
        if last != Gestures.NONE and last != Gestures.I_LOVE_YOU and last != Gestures.POINTING_UP:
            if last in drone.get_gesture_trajectory_mapping():
                print(f'Successfully selected {last} gesture. The corresponding trajectory exists.')
                selected_traj = drone.get_gesture_trajectory_mapping(last)
                params.append(last)
            else:
                print('The Gesture set as param1 has no correponding trajectory recorded')
                drone.no_motion()
                return
        else:
            print('Invalid gesture (it cannot be: None, ILoveYou, Pointing_Up)')
            return       
        
        time.sleep(1.0)
        print(f'Executing the action SearchTraj({params})')
        duration = drone.start_trajectory(params[0])
        time.sleep(duration)

    # elif translated_command == Actions.DEFINE_OBJ_ACTION_MAPPING:
    #     _define_obj_action_mapping(drone, gesture_command, result_gesture_queue, result_object_queue, obj_detection_event, FlightState.FUNCTION_LEVEL)

    elif translated_command == Actions.CREATE_NEW_POINT:
        emit_sound(drone)

        print("Insert as parameter the object")
        param_value = 3
        drone.sound_effect(param_value)
        time.sleep(1.0)
        drone.sound_effect(param_value)
        time.sleep(1.0)
        param_value = 6
        drone.sound_effect(param_value)
        print(result_object_queue.qsize())
        obj_detection_event.set()
        print('Show the object to the camera... You have 2 seconds')
        time.sleep(2) #the object must be show to the camera in 2 seconds.
        obj_detection_event.clear()
        print(result_object_queue.qsize())
        detected_object_list = []
        if result_object_queue.empty():
            print('No object detected.')
            # emit_sound(1) TODO
            return
        else:
            while not result_object_queue.empty():
                detected_object_list.append(result_object_queue.get_nowait())

            print(f'Number of object detected in the 2s interval : {result_object_queue.qsize()}')
            selected_object = None
            min_distance = float('inf')

            for detected_object in detected_object_list:
                # Calculate the center of the bounding box
                bbox_origin_x = detected_object.bounding_box.origin_x
                bbox_origin_y = detected_object.bounding_box.origin_y
                bbox_width = detected_object.bounding_box.width
                bbox_height = detected_object.bounding_box.height
                
                center_bbox_x = bbox_origin_x + bbox_width / 2
                center_bbox_y = bbox_origin_y + bbox_height / 2

                # calculate distance from the center of the screen
                distance = math.sqrt((center_bbox_x - drone.get_CENTER_SCREEN_X()) ** 2 + (center_bbox_y - drone.get_CENTER_SCREEN_Y()) ** 2)
                object_name = detected_object.categories[0].category_name
                print(f'Object {object_name}: Distance from the center: {distance}')

                # Check if this object is the closer to the center respect to the others
                if distance < min_distance:
                    min_distance = distance
                    selected_object = detected_object

            if selected_object:
                from cflib.crazyflie.log import LogConfig
                from cflib.crazyflie.syncLogger import SyncLogger


                lg_stab = LogConfig(name='Stabilizer', period_in_ms=500)
                for v in ['x', 'y', 'z', 'yaw']:
                    lg_stab.add_variable(f'stateEstimate.{v}', 'float')

                with SyncLogger(drone.get_scf(), lg_stab) as logger:
                    for log_entry in logger:
                        _, data, _ = log_entry
                        point = {
                            'x': data['stateEstimate.x'],
                            'y': data['stateEstimate.y'],
                            'z': data['stateEstimate.z'],
                            'yaw': data['stateEstimate.yaw']
                        }
                        # aggiunere point al dizionario e poi uscire dalla funzione
                        object_to_point.update({object_name: point})
                        _save_points()
                        return # esce subito dopo il primo campione

                    # point = {
                    #     'x': 0.0,
                    #     'y': 0.0,
                    #     'z': 0.0,
                    #     'yaw': 0.0
                    # }
                    # aggiunere point al dizionario e poi uscire dalla funzione
                    # object_to_point.update({object_name: point})
                    # return # esce subito dopo il primo campione
                    

                    # poi fare elif con goto_point, recuperando dal dizionario il punto corrispondente all'oggetto

    elif translated_command == Actions.GOTO_POINT:
        emit_sound(drone)

        print("Insert as parameter the object")
        param_value = 3
        drone.sound_effect(param_value)
        time.sleep(1.0)
        drone.sound_effect(param_value)
        time.sleep(1.0)
        param_value = 6
        drone.sound_effect(param_value)
        print(result_object_queue.qsize())
        obj_detection_event.set()
        print('Show the object to the camera... You have 2 seconds')
        time.sleep(2) #the object must be show to the camera in 2 seconds.
        obj_detection_event.clear()
        print(result_object_queue.qsize())
        detected_object_list = []
        if result_object_queue.empty():
            print('No object detected.')
            # emit_sound(1) TODO
            return
        else:
            while not result_object_queue.empty():
                detected_object_list.append(result_object_queue.get_nowait())

            print(f'Number of object detected in the 2s interval : {result_object_queue.qsize()}')
            selected_object = None
            min_distance = float('inf')

            for detected_object in detected_object_list:
                # Calculate the center of the bounding box
                bbox_origin_x = detected_object.bounding_box.origin_x
                bbox_origin_y = detected_object.bounding_box.origin_y
                bbox_width = detected_object.bounding_box.width
                bbox_height = detected_object.bounding_box.height
                
                center_bbox_x = bbox_origin_x + bbox_width / 2
                center_bbox_y = bbox_origin_y + bbox_height / 2

                # calculate distance from the center of the screen
                distance = math.sqrt((center_bbox_x - drone.get_CENTER_SCREEN_X()) ** 2 + (center_bbox_y - drone.get_CENTER_SCREEN_Y()) ** 2)
                object_name = detected_object.categories[0].category_name
                print(f'Object {object_name}: Distance from the center: {distance}')

                # Check if this object is the closer to the center respect to the others
                if distance < min_distance:
                    min_distance = distance
                    selected_object = detected_object

            if selected_object:
                point = object_to_point.get(object_name)

                if point:
                    drone.go_to(point.get('x'), point.get('y'), point.get('z'), point.get('yaw'), 1.0, False)
                else:
                    print(f"No point defined for {object_name} object")

    elif translated_command == Actions.NOT_DEFINED:
        print('[FUNCTION MODE] A command not defined yet')
        # Implement custom actions specific to FUNCTION_LEVEL
        #time.sleep(10.0)

def _define_obj_action_mapping(drone: RobotWrapper, gesture_command: Gestures, result_gesture_queue: Queue, result_object_queue: Queue, obj_detection_event, flight_state: FlightState):
    print('[BASIC_COMMANDS] Define object-action mapping command received')
    print('Waiting for parameters...')
    time.sleep(3.0)
    params = []
    print('Waiting for parameter 1 (gesture whose related action is going to be overwritten)...')
    try:
        t = time.time()
        while not result_gesture_queue.empty():
            last = result_gesture_queue.get_nowait()
        print(time.time()-t)

        # Parameter1: read new gesture
        timeout_duration = 2
        user_gesture = result_gesture_queue.get(timeout=timeout_duration)

        start_time = time.time()

        while (user_gesture == Gestures.NONE):
            # print("in while")
            elapsed_time = time.time() - start_time
            if elapsed_time > timeout_duration:
                print("Gesture selection timed out!")
                drone.no_motion()
                return
            user_gesture = result_gesture_queue.get(timeout=timeout_duration - elapsed_time)
        
    except Empty:
        print("No gesture received in the given timeout period.")
        drone.no_motion(duration=0.4)
        return
    
    print(f"Parameter 1 is: {user_gesture}")
    time.sleep(3.0)

    # Parameter 2. Note: if you are here, then the param1 is valid
    print('Waiting for parameter 2 (object to use to overwrite)...')
    param_value = 3
    drone.sound_effect(param_value)
    time.sleep(1.0)
    drone.sound_effect(param_value)
    time.sleep(1.0)
    param_value = 6
    drone.sound_effect(param_value)
    print(f"Object queue size: {result_object_queue.qsize()}")
    obj_detection_event.set()
    print('Show the object to the camera... You have 5 seconds')
    time.sleep(5.0) #the object must be show to the camera in 5 seconds.
    obj_detection_event.clear()
    print(result_object_queue.qsize())
    detected_object_list = []
    if result_object_queue.empty():
        print('No object detected.')
        drone.no_motion()
        return
    else:
        while not result_object_queue.empty():
            result = result_object_queue.get_nowait()
            # Avoid using person as object detected
            if result.categories[0].category_name != 'person':
                detected_object_list.append(result)

        print(f'Number of object detected in the 5s interval : {result_object_queue.qsize()}')
        selected_object = None
        min_distance = float('inf')

        for detected_object in detected_object_list:
            # Calculate the center of the bounding box
            bbox_origin_x = detected_object.bounding_box.origin_x
            bbox_origin_y = detected_object.bounding_box.origin_y
            bbox_width = detected_object.bounding_box.width
            bbox_height = detected_object.bounding_box.height
            
            center_bbox_x = bbox_origin_x + bbox_width / 2
            center_bbox_y = bbox_origin_y + bbox_height / 2

            # calculate distance from the center of the screen
            distance = math.sqrt((center_bbox_x - drone.get_CENTER_SCREEN_X()) ** 2 + (center_bbox_y - drone.get_CENTER_SCREEN_Y()) ** 2)

            # Check if this object is the closer to the center respect to the others
            if distance < min_distance:
                min_distance = distance
                selected_object = detected_object

        
        if selected_object:
            selected_object=selected_object.categories[0].category_name
            print(f'Object detected is {selected_object}: Distance from the center: {distance}')
            # overwrite related action
            if user_gesture in GesturesMapping.function_gesture_to_action:
                if flight_state == FlightState.BASIC_COMMANDS:
                    basic_action = GesturesMapping.basic_translate_gesture(user_gesture)
                    if basic_action == Actions.NOT_DEFINED:
                        print("The selected gesture does not correspond to any actions in basic mode")
                        return
                    GesturesMapping.basic_object_to_action.update({selected_object: basic_action}) # new basic object-action mapping
                elif flight_state == FlightState.FUNCTION_LEVEL:
                    function_action = GesturesMapping.function_translate_gesture(user_gesture)
                    if function_action == Actions.NOT_DEFINED:
                        print("The selected gesture does not correspond to any actions in function mode")
                        return
                    GesturesMapping.function_object_to_action.update({selected_object: function_action}) # new function object-action mapping

        else: # It should not go inside here, because at this point at least 1 object must be selected.
            print('No object was selected. Shouldn t see this print')
            drone.no_motion()
            return

# ─────────────────────── MAIN EXECUTION LOOP ───────────────────────

def command_robot(result_gesture_queue: Queue, result_object_queue: Queue, obj_detection_event, drone: RobotWrapper, stream1_queue: Queue, stream2_queue: Queue):
    """
    Main control loop for interpreting gestures and commanding the drone.

    :param result_gesture_queue: Queue of recognized gestures.
    :param result_object_queue: Queue of detected objects.
    :param obj_detection_event: Event flag to trigger object detection.
    :param drone: Instance of a RobotWrapper drone.
    :param stream1_queue: (Unused placeholder).
    :param stream2_queue: (Unused placeholder).
    """
    # Connect to drone
    drone.connect()
    
    # Start streaming in separate thread
    drone.start_stream()
    start_mjpeg_server(drone, port=5000)
    print("[Main] Drone, video streaming, and web viewer initialized")

    print('Starting command drone')
    state = FlightState.BASIC_COMMANDS # Initial state
    recent_gestures = []  # List to keep track of recent gestures
    last_gesture = ''

    current_pid = os.getpid()
    print("PID del processo loopProva:", current_pid)

    # Thread for keyboard keys
    listener = keyboard.Listener(on_press=on_press)
    listener.start()

    if drone.get_move_enable():
        drone.reset_kalman_estimator()

    i = 0

    print(f"Drone {drone.__class__} process: starting loop....")

    while drone.get_running():
        obj_detection_event.set() # object detection set by default to enable object-action dynamic mapping

        # if an object is recognized
        if not result_object_queue.empty():
            object_command = result_object_queue.get()
            object_command = object_command.categories[0].category_name
            if state == FlightState.BASIC_COMMANDS and object_command in GesturesMapping.basic_object_to_action.keys():
                print(f"Received basic object gesture: {object_command} that is mapped into {GesturesMapping.basic_translate_object(object_command)}")
                handle_basic_commands(drone, result_gesture_queue, result_object_queue, obj_detection_event, object_command=object_command)
            elif state == FlightState.FUNCTION_LEVEL and object_command in GesturesMapping.basic_object_to_action.keys():
                print(f"Received basic object gesture: {object_command} that is mapped into {GesturesMapping.function_translate_object(object_command)}")
                handle_function_level_commands(drone, result_gesture_queue, result_object_queue, obj_detection_event, object_command=object_command)

        if not result_gesture_queue.empty():
            obj_detection_event.clear() # if a gesture is captured then it is object detection is turned off
            gesture_command = result_gesture_queue.get()
            if(gesture_command == last_gesture):
                continue
            last_gesture = gesture_command
            print(f"Received gesture: {gesture_command}")

            # Add recognized gesture to the recent_gestures list
            if gesture_command != Gestures.NONE: # None sometimes comes out when we change the gesture, so we dont take it into account
                recent_gestures.append(gesture_command)
                if len(recent_gestures) > 4:  # Keep only the last 4 gestures
                    recent_gestures.pop(0)

            # Check if the palm-fist-palm-fist sequence is detected -> change flight mode
            if recent_gestures == [Gestures.OPEN_PALM, Gestures.CLOSED_FIST, Gestures.OPEN_PALM, Gestures.CLOSED_FIST]:
                if state == FlightState.BASIC_COMMANDS:
                    print('Switching to FUNCTION_LEVEL mode')
                    state = FlightState.FUNCTION_LEVEL
                    drone.sound_effect(12)
                    time.sleep(1)
                    drone.sound_effect(0)
                else:
                    print('Switching to BASIC_COMMANDS mode')
                    state = FlightState.BASIC_COMMANDS
                    drone.sound_effect(12)
                    time.sleep(1)
                    drone.sound_effect(0)
                recent_gestures.clear()  # Reset sequence after transition

            if gesture_command == Gestures.OPEN_PALM or gesture_command == Gestures.NONE or gesture_command == Gestures.CLOSED_FIST:
                continue

            # Handle commands based on the current mode
            if state == FlightState.BASIC_COMMANDS:
                state = FlightState.BUSY
                handle_basic_commands(drone, result_gesture_queue, result_object_queue, obj_detection_event, gesture_command=gesture_command)
                while not result_gesture_queue.empty(): #try to empty the queue (because during the action it may have recognize some gestures. it should be faster than the feeder, so it shouldn t block.
                    result_gesture_queue.get_nowait()
                state = FlightState.BASIC_COMMANDS
            elif state == FlightState.FUNCTION_LEVEL:
                state = FlightState.BUSY
                handle_function_level_commands(drone, result_gesture_queue, result_object_queue, obj_detection_event, gesture_command=gesture_command)
                while not result_gesture_queue.empty():
                    result_gesture_queue.get_nowait() 
                state = FlightState.FUNCTION_LEVEL