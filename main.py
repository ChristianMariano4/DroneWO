import multiprocessing
from controller.robot_implementations.tello_wrapper import TelloWrapper
import utils.robot_commander as robot_commander
import utils.gestures as gestures
import utils.objects as objects

if __name__ == '__main__':
        multiprocessing.set_start_method('spawn')

        #  Shared resources
        stream1_queue = multiprocessing.Queue(maxsize=3) # Gesture
        stream2_queue = multiprocessing.Queue(maxsize=3) # Object
        result_gesture_queue = multiprocessing.Queue()
        result_object_queue = multiprocessing.Queue()
        obj_detection_event = multiprocessing.Event()

        # Start gesture and object recognizer workers
        gesture_process = multiprocessing.Process(
                target=gestures.gesture_recognizer_function, 
                args=(stream1_queue, result_gesture_queue),
                daemon=True
        )
        gesture_process.start()


        object_process = multiprocessing.Process(
                target=objects.object_recognizer_function, 
                args=(stream2_queue, result_gesture_queue, obj_detection_event),
                daemon=True
        )
        object_process.start()

        # Create drone
        drone = TelloWrapper(stream1_queue, stream2_queue, move_enable=True)

        # Start the dron dommand loop in the main process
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
            gesture_process.terminate()
            object_process.terminate()
            gesture_process.join()
            object_process.join()
            drone.stop_stream()
            drone.disconnect()
            print("[Main] Shutdown complete.")