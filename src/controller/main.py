"""
Main entry point for the Drone-WO system.

This script:\n
- Initializes queues and events for inter-process communication\n
- Starts gesture and object recognition workers in parallel processes\n
- Instantiates the drone wrapper (e.g., Tello, Crazyflie)\n
- Launches the main gesture-driven drone control loop\n

Modules used:\n
- drone wrapper: Handles connection and control of the drone\n
- `gesture_recognizer_function`: Detects human hand gestures\n
- `object_recognizer_function`: Detects objects via real-time video\n
- `command_robot`: Main event loop for interpreting gestures and controlling the drone\n
"""
import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

import multiprocessing
from src.controller.robot_implementations.tello_wrapper import TelloWrapper
from src.controller.robot_implementations.crazyflie_wrapper import CrazyflieWrapper
import src.controller.utils.robot_commander as robot_commander
import src.controller.utils.gestures as gestures
import src.controller.utils.objects as objects

# ─────────────────────── CONFIGURATION ───────────────────────
# Set to True to use keyboard simulation instead of camera-based gesture recognition
KEYBOARD_SIMULATION_MODE = False  # Change this to False for camera mode

if __name__ == '__main__':
        multiprocessing.set_start_method('spawn')

        # ─────────── Inter-process Communication Queues ───────────
        stream1_queue = multiprocessing.Queue(maxsize=3)    # For sending video frames to gesture recognizer
        stream2_queue = multiprocessing.Queue(maxsize=3)    # For sending video frames to object recognizer
        result_gesture_queue = multiprocessing.Queue()      # Output queue for detected gestures  
        result_object_queue = multiprocessing.Queue()       # Output queue for detected objects
        obj_detection_event = multiprocessing.Event()       # Signals when object detection should be triggered

    # ─────────── Start Gesture Recognition Worker ───────────
        if KEYBOARD_SIMULATION_MODE:
            # Use keyboard simulation mode
            gesture_process = multiprocessing.Process(
                target=gestures.gesture_recognizer_function,
                args=(stream1_queue, result_gesture_queue, None, True),  # simulation_mode=True
                daemon=True
            )
        else:
            # Use camera-based recognition
            gesture_process = multiprocessing.Process(
                target=gestures.gesture_recognizer_function,
                args=(stream1_queue, result_gesture_queue),
                daemon=True
            )
        
        gesture_process.start()
        # ─────────── Start Object Detection Worker ───────────
        object_process = multiprocessing.Process(
                target=objects.object_recognizer_function, 
                args=(stream2_queue, result_object_queue, obj_detection_event),
                daemon=True
        )
        object_process.start()

        # ─────────── Initialize Drone ───────────
        # drone = TelloWrapper(stream1_queue, stream2_queue, move_enable=True)
        drone = CrazyflieWrapper(stream1_queue, stream2_queue, move_enable=False)


        # ─────────── Main Drone Command Loop ───────────
        try:
            robot_commander.command_robot(
                  result_gesture_queue,
                  result_object_queue,
                  obj_detection_event,
                  drone,
                  stream1_queue,
                  stream2_queue,
            )
        except KeyboardInterrupt:
            print("[Main] CTRL‑C received, shutting down…")
        finally:
            # Clean up subprocesses and drone resources
            gesture_process.terminate()
            object_process.terminate()
            gesture_process.join()
            object_process.join()
            drone.stop_stream()
            drone.disconnect()
            print("[Main] Shutdown complete.")