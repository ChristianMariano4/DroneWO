import multiprocessing
import time
import cv2
import threading
import queue
from djitellopy import Tello

from controller.abs.robot_wrapper import RobotWrapper
from utils.robot_commander import adjust_exposure, sharpen_image


class _TelloStreamingThread(threading.Thread):
    """
    Thread that continuously pulls frames from the Tello drone and updates shared queues
    with only the newest frame.
    """

    def __init__(self, tello: Tello, stream1_q: multiprocessing.Queue, stream2_q: multiprocessing.Queue, frame_buffer_q: multiprocessing.Queue):
        super().__init__(daemon=True)
        self.tello = tello
        self.stream1_q = stream1_q
        self.stream2_q = stream2_q
        self.frame_buffer_q = frame_buffer_q
        self.fps_avg_frame_count = 10
        self.gesture_trajectory_mapping = {} # Gesture-to-trajectory mapping

    def start_streaming(self):
        self.running = True
        self.start()

    def stop_streaming(self):
        self.running = False

    def run(self):
        frame_count = 0
        start = time.time()
        print("Tello streaming thread started.")

        try:
            while self.running:
                frame = self.tello.get_frame_read().frame
                if frame is None:
                    continue

                for q in (self.stream1_q, self.stream2_q):
                    try:
                        while True:
                            q.get_nowait()
                    except queue.Empty:
                        pass
                    try:
                        q.put_nowait(frame)
                    except queue.Full:
                        pass

                try:
                    while True:
                        self.frame_buffer_q.get_nowait()
                except queue.Empty:
                    pass

                try:
                    self.frame_buffer_q.put_nowait(frame)
                except queue.Full:
                    pass

                frame_count += 1
                if frame_count % self.fps_avg_frame_count == 0:
                    elapsed = time.time() - start
                    fps = self.fps_avg_frame_count / elapsed
                    # print(f"[StreamThread] Streaming FPS: {fps:.1f}")
                    start = time.time()
        except Exception as e:
            print(f"Tello stream error: {repr(e)}")
            import traceback
            traceback.print_exc()
        finally:
            print("Tello streaming thread stopped.")

class _FrameReader:
    """Helper class to retrieve and enhance the latest frame."""
    def __init__(self, frame_buffer_q: multiprocessing.Queue):
        self.buffer_q = frame_buffer_q

    @property
    def frame(self):
        try:
            frame = self.buffer_q.get_nowait()
            frame = adjust_exposure(frame, alpha=1.3, beta=-30)
            return sharpen_image(frame)
        except queue.Empty:
            return None


class TelloWrapper(RobotWrapper):
    """Concrete implementation of RobotWrapper for DJI Tello using djitellopy."""

    def __init__(self, stream1_q : multiprocessing.Queue, stream2_q: multiprocessing.Queue, move_enable: bool = False):
        super().__init__(move_enable)
        self.stream1_q = stream1_q 
        self.stream2_q  = stream2_q
        self.frame_buffer_q = queue.Queue()
        self.tello = Tello()
        self.streaming_thread = None
        self.stream_on = False

    # ───── Basic drone control ─────
    def connect(self):
        self.tello.connect()
        print("Connected to Tello")
        print(f"Battery: {self.tello.get_battery()}")

    def disconnect(self):
        self.stop_stream()
        self.tello.end()
        print("Disconnected from Tello")

    def takeoff(self, height, duration):
        if self.move_enable:
            self.tello.takeoff()
        else:
            print("Command 'takeoff' ignored: movement not enabled")

    def land(self, height, duration):
        if self.move_enable:
            self.tello.land()
        else:
            print("Command 'land' ignored: movement not enabled")

    def move_forward(self, distance: int):
        if self.move_enable:
            self.tello.move_forward(distance)
        else:
            print("Command 'move_forward' ignored: movement not enabled")

    def move_backward(self, distance: int):
        if self.move_enable:
            self.tello.move_back(distance)
        else:
            print("Command 'move_backward' ignored: movement not enabled")

    def move_left(self, distance: int):
        if self.move_enable:
            self.tello.move_left(distance)
        else:
            print("Command 'move_left' ignored: movement not enabled")

    def move_right(self, distance: int):
        if self.move_enable:
            self.tello.move_right(distance)
        else:
            print("Command 'move_right' ignored: movement not enabled")

    def move_up(self, distance: int):
        if self.move_enable:
            self.tello.move_up(distance)
        else:
            print("Command 'move_up' ignored: movement not enabled")

    def move_down(self, distance: int):
        if self.move_enable:
            self.tello.move_down(distance)
        else:
            print("Command 'move_down' ignored: movement not enabled")

    def turn_ccw(self, degree: int):
        if self.move_enable:
            self.tello.rotate_counter_clockwise(degree)
        else:
            print("Command 'turn_ccw' ignored: movement not enabled")

    def turn_cw(self, degree: int):
        if self.move_enable:
            self.tello.rotate_clockwise(degree)
        else:
            print("Command 'turn_cw' ignored: movement not enabled")

    # ───── Trajectory and custom motions ─────
    def define_trajectory(self, trajectory_id, traj_data): pass
    def start_trajectory(self): pass
    def upload_trajectory(self): pass
    def record_trajectory(self): pass
    def go_to(self, x, y, z, yaw, duration, relative=True): pass
    def reset_kalman_estimator(self): pass
    def sound_effect(self, value): pass
    def keep_active(self): pass

    def run_sequence(self: RobotWrapper, trajectory_id, duration):
        if self.move_enable:
            if not self.is_flying:
                self.takeoff(height=0.4, duration=2.0)
                time.sleep(2.0)
                self.is_flying = True
            self.start_trajectory(trajectory_id, time_scale=1.0, relative=True)

    def no_motion(self, duration=0.4):
        if self.move_enable and self.is_flying:
            self.tello.rotate_counter_clockwise(36)     # -pi/5 ~ -36°
            time.sleep(duration)
            self.tello.rotate_clockwise(72)          # +2pi/5 ~ +72°
            time.sleep(duration * 2)
            self.tello.rotate_counter_clockwise(36)  # -pi/5 ~ -36° to go back to center
            time.sleep(duration)
        else:
            print("Not in FLIGHT_MODE, or not flying.")

    def victory_motion(self, duration=0.5):
        if self.move_enable and self.is_flying:
            self.tello.move_up(30)
            time.sleep(duration)
            self.tello.move_down(30)
            time.sleep(duration)
            self.tello.move_up(30)
            time.sleep(duration)
            self.tello.move_down(30)
            time.sleep(duration)
        else:
            print("Not in flight or not in FLIGHT_MODE.")

    # ───── Streaming control ─────
    def start_stream(self):
        if not self.stream_on:
            self.tello.streamon()
            self.streaming_thread = _TelloStreamingThread(
                self.tello, self.stream1_q, self.stream2_q , self.frame_buffer_q
            )
            self.streaming_thread.start_streaming()
            self.stream_on = True
            print("[Wrapper] Tello video stream started.")

    def stop_stream(self):
        if self.stream_on:
            if self.streaming_thread:
                self.streaming_thread.stop_streaming()
                self.streaming_thread.join(timeout=2.0)
                self.streaming_thread = None
            self.tello.streamoff()
            self.stream_on = False
            print("[Wrapper] Tello video stream stopped.")

    def get_frame_reader(self):
        return _FrameReader(self.frame_buffer_q)
    
    @staticmethod
    def get_CENTER_SCREEN_X(): pass

    @staticmethod
    def get_CENTER_SCREEN_Y(): pass