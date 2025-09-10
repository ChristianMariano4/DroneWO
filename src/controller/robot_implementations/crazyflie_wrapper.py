"""
───────────────────────────────────────────────────────────────
Crazyflie Drone Wrapper and Video Streaming Handler

This module provides an implementation of RobotWrapper for the 
Crazyflie drone using `cflib`, along with a threaded video 
streaming mechanism that publishes the latest camera frame into 
shared multiprocessing queues.

Key features:
- Safe abstraction for Crazyflie flight control
- Live video streaming via multiprocessing queues from AI-deck
- Flight motions: takeoff, land, motion, victory, no_motion
- Trajectory execution and recording capabilities
───────────────────────────────────────────────────────────────
"""

import json
import math
import os
import sys
import time
import cv2
import logging
import numpy as np
from typing import Tuple
import socket
import struct
import threading
import multiprocessing
import queue

import src.controller.utils.general_utils as utils
from src.controller.interfaces.robot_wrapper import RobotWrapper

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.mem import MemoryElement
from cflib.crazyflie.mem import Poly4D
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.syncLogger import SyncLogger
from cflib.crazyflie.commander import Commander

from cflib.utils import uri_helper

# object detection screen dimension. note: (0,0) is the top-left screen corner
CENTER_SCREEN_X = 162.5
CENTER_SCREEN_Y = 122.5

MOVEMENT_MIN = 20
MOVEMENT_MAX = 300

SCENE_CHANGE_DISTANCE = 120
SCENE_CHANGE_ANGLE = 90

def adjust_exposure(img, alpha=1.0, beta=0):
    """
    Adjust the exposure of an image.
    
    :param img: Input image
    :param alpha: Contrast control (1.0-3.0). Higher values increase exposure.
    :param beta: Brightness control (0-100). Higher values add brightness.
    :return: Exposure adjusted image
    """
    # Apply exposure adjustment using the formula: new_img = img * alpha + beta
    new_img = cv2.convertScaleAbs(img, alpha=alpha, beta=beta)
    return new_img

def sharpen_image(img):
    """
    Apply a sharpening filter to an image.
    
    :param img: Input image
    :return: Sharpened image
    """
    # Define a sharpening kernel
    kernel = np.array([[0, -1, 0],
                       [-1, 5, -1],
                       [0, -1, 0]])
    
    # Apply the sharpening filter
    sharpened = cv2.filter2D(img, -1, kernel)
    return sharpened

# ─────────────────────── AI-DECK CLIENT ───────────────────────

class AIDeckClient:
    def __init__(self, ip="192.168.4.1", port=5000):
        self.ip = ip
        self.port = port
        self.socket = None
        self.connected = False

    def connect(self):
        """Open a TCP connection to the AI-deck, which streams image data continuously."""
        try:
            print(f"Connecting to AI-deck at {self.ip}:{self.port}...")
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.connect((self.ip, self.port))
            self.connected = True
            print("AI-deck connection established.")
        except Exception as e:
            print(f"Failed to connect to AI-deck: {e}")
            self.connected = False
            raise

    def rx_bytes(self, size):
        """Ensure exactly size bytes are received from the socket"""
        data = bytearray()
        while len(data) < size:
            chunk = self.socket.recv(size - len(data))
            if not chunk:
                raise ConnectionError("Socket connection broken")
            data.extend(chunk)
        return data
    
    def receive_image_packet(self):
        """Receive and parse an image packet from the AI-deck"""
        if not self.connected:
            return None, None, None
            
        try:
            # Get image packet header
            header = self.rx_bytes(4)
            length, routing, function = struct.unpack('<HBB', header)

            img_header = self.rx_bytes(length - 2)
            magic, width, height, depth, img_format, size = struct.unpack('<BHHBBI', img_header)

            if magic != 0xBC:
                return None, None, None

            # Start receiving the image, packet by packet
            img_stream = bytearray()
            while len(img_stream) < size:
                packet_header = self.rx_bytes(4)
                chunk_length, dst, src = struct.unpack('<HBB', packet_header)
                chunk = self.rx_bytes(chunk_length - 2)
                img_stream.extend(chunk)
            
            return img_stream, img_format, (width, height)
            
        except Exception as e:
            print(f"Error receiving image packet: {e}")
            return None, None, None
    
    def close(self):
        """Close the socket connection"""
        if self.socket:
            self.socket.close()
            self.connected = False
            print("AI-deck connection closed.")

# ─────────────────────── STREAMING THREAD ───────────────────────

def detect_phone_screen(frame):
    """Detect the smartphone screen area in the frame."""
    # Convert to grayscale
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    
    # Find edges
    edges = cv2.Canny(gray, 50, 150)
    
    # Find contours
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    # Find the largest rectangular contour (likely the phone screen)
    largest_area = 0
    best_rect = None
    
    for contour in contours:
        # Approximate the contour to a polygon
        epsilon = 0.02 * cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, epsilon, True)
        
        # If it's a rectangle (4 vertices)
        if len(approx) == 4:
            area = cv2.contourArea(contour)
            if area > largest_area:
                largest_area = area
                x, y, w, h = cv2.boundingRect(contour)
                best_rect = (x, y, w, h)
    
    return best_rect

def detect_phone_screen(frame):
    """Detect the smartphone screen area in the frame."""
    # Convert to grayscale
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    
    # Find edges
    edges = cv2.Canny(gray, 50, 150)
    
    # Find contours
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    # Find the largest rectangular contour (likely the phone screen)
    largest_area = 0
    best_rect = None
    
    for contour in contours:
        # Approximate the contour to a polygon
        epsilon = 0.02 * cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, epsilon, True)
        
        # If it's a rectangle (4 vertices)
        if len(approx) == 4:
            area = cv2.contourArea(contour)
            if area > largest_area:
                largest_area = area
                x, y, w, h = cv2.boundingRect(contour)
                best_rect = (x, y, w, h)
    
    return best_rect

class OBSStreamingThread(threading.Thread):
    def __init__(self, stream1_q, stream2_q, frame_buffer_q, device_index=2):
        super().__init__(daemon=True)
        self.cap = cv2.VideoCapture(device_index)
        self.stream1_q = stream1_q
        self.stream2_q = stream2_q
        self.frame_buffer_q = frame_buffer_q
        self.running = False
        self.phone_rect = None  # Store detected phone area

    def run(self):
        print("OBS streaming thread started.")
        frame_count = 0
        
        while self.running:
            ret, frame = self.cap.read()
            if not ret:
                continue

            # Auto-detect phone screen on first frames
            if frame_count < 10 and self.phone_rect is None:
                detected_rect = detect_phone_screen(frame)
                if detected_rect:
                    self.phone_rect = detected_rect
                    print(f"Detected phone screen at: {self.phone_rect}")

            # Crop to phone screen if detected
            # if self.phone_rect:
            #     x, y, w, h = self.phone_rect
            #     frame = frame[y:y+h, x:x+w]
            
            # Optional: resize to expected dimensions
            # frame = cv2.resize(frame, (324, 244))  # Adjust to your needs

            # frame = cv2.resize(frame, (640, 480))           # same aspect/size as training
            frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)  # MediaPipe & TF expect RGB
            
            frame_count += 1

            for q in (self.stream1_q, self.stream2_q):
                try:
                    while not q.empty():
                        q.get_nowait()
                    q.put_nowait(frame)
                except queue.Full:
                    pass
                except queue.Empty:
                    pass

            try:
                while not self.frame_buffer_q.empty():
                    self.frame_buffer_q.get_nowait()
                self.frame_buffer_q.put_nowait(frame)
            except queue.Full:
                pass

            cv2.imshow("OBS Feed", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                self.running = False
                break

        self.cap.release()
        cv2.destroyAllWindows()
        print("OBS streaming thread stopped.")


    def start_streaming(self):
        self.running = True
        self.start()

    def stop_streaming(self):
        self.running = False
        if self.cap.isOpened():
            self.cap.release()


class _CrazyflieStreamingThread(threading.Thread):
    """
    Background thread to continuously fetch frames from the Crazyflie AI-deck
    video feed and push them into two real-time queues and a shared buffer queue.
    """
    def __init__(self, ai_deck_client: AIDeckClient, stream1_q: multiprocessing.Queue, 
                 stream2_q: multiprocessing.Queue, frame_buffer_q: queue.Queue):
        super().__init__(daemon=True)
        self.ai_deck_client = ai_deck_client
        self.stream1_q = stream1_q
        self.stream2_q = stream2_q
        self.frame_buffer_q = frame_buffer_q
        self.fps_avg_frame_count = 10
        self.running = False

    def start_streaming(self):
        """Start the streaming thread."""
        self.running = True
        self.start()

    def stop_streaming(self):
        """Stop the streaming thread."""
        self.running = False

    def run(self):
        """Main loop for streaming frames."""
        frame_count = 0
        start = time.time()
        print("Crazyflie AI-deck streaming thread started.")

        try:
            while self.running:
                img_stream, img_format, dimensions = self.ai_deck_client.receive_image_packet()
                if img_stream is None:
                    continue

                # Convert image data to OpenCV format
                if img_format == 0:  # Bayer format (raw sensor data)
                    bayer_img = np.frombuffer(img_stream, dtype=np.uint8).reshape((244, 324))
                    frame = cv2.cvtColor(bayer_img, cv2.COLOR_BayerBG2BGR)
                else:  # JPEG format
                    nparr = np.frombuffer(img_stream, np.uint8)
                    frame = cv2.imdecode(nparr, cv2.IMREAD_UNCHANGED)

                if frame is None:
                    continue

                # Clear and push latest frame to stream1_q and stream2_q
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

                # Update frame_buffer_q with most recent frame
                try:
                    while True:
                        self.frame_buffer_q.get_nowait()
                except queue.Empty:
                    pass

                try:
                    self.frame_buffer_q.put_nowait(frame)
                except queue.Full:
                    pass

                # Display frame in OpenCV window
                cv2.imshow('Crazyflie AI-deck Stream', frame)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    print("OpenCV window closed by user")
                    self.running = False

                # Print streaming FPS every N frames
                frame_count += 1
                if frame_count % self.fps_avg_frame_count == 0:
                    elapsed = time.time() - start
                    fps = self.fps_avg_frame_count / elapsed
                    # print(f"[StreamThread] AI-deck Streaming FPS: {fps:.1f}")
                    start = time.time()
                    
        except Exception as e:
            print(f"Crazyflie AI-deck stream error: {repr(e)}")
            import traceback
            traceback.print_exc()
        finally:
            cv2.destroyAllWindows()
            print("Crazyflie AI-deck streaming thread stopped.")

# ─────────────────────── FRAME READER ───────────────────────

class _FrameReader:
    """Helper class to retrieve and enhance the latest Crazyflie frame from a buffer queue."""
    def __init__(self, frame_buffer_q: queue.Queue):
        self.buffer_q = frame_buffer_q

    @property
    def frame(self):
        try:
            frame = self.buffer_q.get_nowait()
            frame = adjust_exposure(frame, alpha=1.3, beta=-30)
            return sharpen_image(frame)
        except queue.Empty:
            return None

def cap_distance(distance):
    if distance < MOVEMENT_MIN:
        return MOVEMENT_MIN
    elif distance > MOVEMENT_MAX:
        return MOVEMENT_MAX
    return distance

# ─────────────────────── CRAZYFLIE WRAPPER ───────────────────────

class CrazyflieWrapper(RobotWrapper):
    """
    Concrete implementation of RobotWrapper for Crazyflie drones using cflib.
    Includes movement commands, motion sequences, streaming, and trajectory-based actions.
    """
    def __init__(self, stream1_q: multiprocessing.Queue, stream2_q: multiprocessing.Queue, move_enable: bool = False):
        super().__init__(move_enable=move_enable)
        self.stream1_q = stream1_q
        self.stream2_q = stream2_q
        self.frame_buffer_q = queue.Queue()
        
        self.cf = Crazyflie(rw_cache='./cache')
        self.streaming_thread = None
        self.stream_on = False
        self.connected = False
        # self.link_uri = 'radio://0/80/2M/E7E7E7E7E7'
        self.link_uri = 'radio://0/40/2M/BADF00D003'
        # self.link_uri = 'radio://0/80/2M/BADCAFE005'
        self.z_target = 0.5  # Default target height in meters
        
        # Video streaming components
        self.ai_deck_client = None

        # Re-load old trajectories (persistent memory)
        self._load_trajectories()

    # ───── BASIC DRONE CONTROL ─────
    def get_scf(self):
        return self.scf
    
    def connect(self):
        """Connect to the Crazyflie"""
        cflib.crtp.init_drivers()
        self.scf = SyncCrazyflie(self.link_uri, cf=self.cf)
        
        try:
            self.scf.open_link()
            
            # Wait for stable connection
            time.sleep(2.0)
            
            # Enable high level commander
            self.scf.cf.param.set_value("commander.enHighLevel", "1")
            time.sleep(0.5)
            
            # Assign commander AFTER connection
            self.commander = self.scf.cf.high_level_commander
            
            # Reset and wait for Kalman estimator stabilization
            if self.move_enable:
                self.reset_kalman_estimator()
            
            self.connected = True
            print("Connected to Crazyflie - Ready for flight")
            
        except Exception as e:
            print(f"Connection failed: {e}")
            if hasattr(self, 'scf'):
                self.scf.close_link()
            raise

    def disconnect(self):
        """Stops streaming (if active) and disconnects from the drone."""
        self.stop_stream()
        if hasattr(self, 'scf') and self.connected:
            self.scf.close_link()
        self.connected = False
        print("Disconnected from Crazyflie")

    def takeoff(self, height=0.5, duration=3):
        """Initiates drone takeoff."""
        if self.move_enable:
            self.commander.takeoff(height, duration)
            time.sleep(duration)
            self.is_flying = True
        else:
            print("Command 'takeoff' ignored: movement not enabled")

    def land(self, height=0.0, duration=4.5):
        """Initiates drone landing."""
        if self.move_enable:
            self.commander.land(height, duration)
            time.sleep(duration)
            self.is_flying = False
        else:
            print("Command 'land' ignored: movement not enabled")

    def go_to(self, x, y, z, yaw, duration, relative=True):
        """Move to a specific position."""
        if self.move_enable:
            self.commander.go_to(x, y, z, yaw, duration, relative)
        else:
            print("Command 'go_to' ignored: movement not enabled")

    # ───── MOVEMENT COMMANDS ─────

    def move_forward(self, distance: int) -> bool:
        """Moves the drone forward by a given distance (in cm)."""
        if self.move_enable and self.is_flying:
            dist_m = cap_distance(distance) / 100.0  # Convert cm to meters
            self.go_to(dist_m, 0, 0, 0, 2.0, relative=True)
            time.sleep(2.0)
            return True
        else:
            print("Command 'move_forward' ignored: movement not enabled or not flying")
            return False
    
    def move_backward(self, distance: int) -> bool:
        """Moves the drone backward by a given distance (in cm)."""
        if self.move_enable and self.is_flying:
            dist_m = cap_distance(distance) / 100.0
            self.go_to(-dist_m, 0, 0, 0, 2.0, relative=True)
            time.sleep(2.0)
            return True
        else:
            print("Command 'move_backward' ignored: movement not enabled or not flying")
            return False
    
    def move_left(self, distance: int) -> bool:
        """Moves the drone left by a given distance (in cm)."""
        if self.move_enable and self.is_flying:
            dist_m = cap_distance(distance) / 100.0
            self.go_to(0, -dist_m, 0, 0, 2.0, relative=True)
            time.sleep(2.0)
            return True
        else:
            print("Command 'move_left' ignored: movement not enabled or not flying")
            return False

    def move_right(self, distance: int) -> bool:
        """Moves the drone right by a given distance (in cm)."""
        if self.move_enable and self.is_flying:
            dist_m = cap_distance(distance) / 100.0
            self.go_to(0, dist_m, 0, 0, 2.0, relative=True)
            time.sleep(2.0)
            return True
        else:
            print("Command 'move_right' ignored: movement not enabled or not flying")
            return False
    
    def move_up(self, distance: int) -> bool:
        """Moves the drone upward by a given distance (in cm)."""
        if self.move_enable and self.is_flying:
            dist_m = cap_distance(distance) / 100.0
            self.go_to(0, 0, dist_m, 0, 2.0, relative=True)
            time.sleep(2.0)
            return True
        else:
            print("Command 'move_up' ignored: movement not enabled or not flying")
            return False
    
    def move_down(self, distance: int) -> bool:
        """Moves the drone downward by a given distance (in cm)."""
        if self.move_enable and self.is_flying:
            dist_m = cap_distance(distance) / 100.0
            self.go_to(0, 0, -dist_m, 0, 2.0, relative=True)
            time.sleep(2.0)
            return True
        else:
            print("Command 'move_down' ignored: movement not enabled or not flying")
            return False

    def turn_ccw(self, degree: int) -> bool:
        """Rotates the drone counterclockwise by the given number of degrees."""
        if self.move_enable and self.is_flying:
            angle_rad = math.radians(degree)
            self.go_to(0, 0, 0, angle_rad, 2.0, relative=True)
            time.sleep(2.0)
            return True
        else:
            print("Command 'turn_ccw' ignored: movement not enabled or not flying")
            return False

    def turn_cw(self, degree: int) -> bool:
        """Rotates the drone clockwise by the given number of degrees."""
        if self.move_enable and self.is_flying:
            angle_rad = math.radians(-degree)
            self.go_to(0, 0, 0, angle_rad, 2.0, relative=True)
            time.sleep(2.0)
            return True
        else:
            print("Command 'turn_cw' ignored: movement not enabled or not flying")
            return False

    # ───── SPECIAL MOTION ─────

    def no_motion(self, duration=0.4):
        """
        Perform a playful motion (oscillating spin) if in-flight.
        """
        if self.move_enable and self.is_flying:
            self.go_to(0, 0, 0, -math.pi / 5, duration)
            time.sleep(duration)
            self.go_to(0, 0, 0, 2 * math.pi / 5, duration * 2)
            time.sleep(duration * 2)
            self.go_to(0, 0, 0, -math.pi / 5, duration)
            time.sleep(duration)
        else:
            print("No motion -> Not in FLIGHT_MODE, or not flying.")

    def victory_motion(self, duration=0.5):
        """
        Perform a celebratory up-down movement.
        """
        if self.move_enable and self.is_flying:
            for _ in range(2):
                self.go_to(0, 0, 0.2, 0, duration)
                time.sleep(duration)
                self.go_to(0, 0, -0.2, 0, duration)
                time.sleep(duration)
        else:
            print("Not in flight or not in FLIGHT_MODE.")

    def rotate_360(self, duration=2.0):
        """Perform a 360-degree rotation."""
        if self.move_enable and self.is_flying:
            self.go_to(0, 0, 0, math.pi, duration / 2)
            time.sleep(duration)
            self.go_to(0, 0, 0, -math.pi, duration / 2)
            time.sleep(duration)
        else:
            print("Not in flight or not in FLIGHT_MODE.")

    # ───── STREAMING CONTROL ─────

    # def start_stream(self):
    #     """Start AI-deck's video stream and attach background streaming thread."""
    #     # if not self.stream_on:
    #     #     try:
    #     #         if self.ai_deck_client is None:
    #     #             self.ai_deck_client = AIDeckClient()
                
    #     #         self.ai_deck_client.connect()
                
    #     #         self.streaming_thread = _CrazyflieStreamingThread(
    #     #             self.ai_deck_client, self.stream1_q, self.stream2_q, self.frame_buffer_q
    #     #         )
    #     #         self.streaming_thread.start_streaming()
    #     #         self.stream_on = True
    #     #         print("[Wrapper] Crazyflie AI-deck video stream started.")
                
    #     #     except Exception as e:
    #     #         print(f"Failed to start AI-deck stream: {e}")
    #     #         self.stream_on = False
    #     pass

    # def stop_stream(self):
    #     """Stop AI-deck's video stream and terminate streaming thread."""
    #     # if self.stream_on:
    #     #     if self.streaming_thread:
    #     #         self.streaming_thread.stop_streaming()
    #     #         self.streaming_thread.join(timeout=2.0)
    #     #         self.streaming_thread = None
            
    #     #     if self.ai_deck_client:
    #     #         self.ai_deck_client.close()
                
    #     #     self.stream_on = False
    #     #     print("[Wrapper] Crazyflie AI-deck video stream stopped.")
    #     pass

    def start_stream(self):
        if not self.stream_on:
            self.streaming_thread = OBSStreamingThread(
                self.stream1_q, self.stream2_q, self.frame_buffer_q, device_index=2
            )
            self.streaming_thread.start_streaming()
            self.stream_on = True
            print("[Wrapper] OBS webcam stream started.")

    def stop_stream(self):
        if self.stream_on:
            self.streaming_thread.stop_streaming()
            self.streaming_thread.join(timeout=2.0)
            self.stream_on = False
            print("[Wrapper] OBS webcam stream stopped.")

    def get_frame_reader(self):
        return _FrameReader(self.frame_buffer_q)

    # def get_frame_reader(self):
    #     """Return a frame reader to retrieve latest enhanced video frame."""
    #     # return _FrameReader(self.frame_buffer_q)
    #     pass

    # ───── TRAJECTORY MANAGEMENT ─────

    def get_move_enable(self):
        """Return whether drone movement is enabled (bool)."""
        return self.move_enable
    
    def get_is_flying(self):
        """Return the current flight status (True if flying, False otherwise)."""
        return self.is_flying
    
    def set_is_flying(self, value):
        """Set the internal flag indicating whether the drone is flying."""
        self.is_flying = value



    def _save_trajectories(self):
        """Salva il mapping gesture -> traiettoria su file JSON."""
        with open(utils.TRAJ_FILE, "w") as f:
            json.dump(self.gesture_trajectory_mapping, f)

    def _load_trajectories(self):
        """Carica il mapping gesture -> traiettoria da file JSON, se esiste."""
        if os.path.exists(utils.TRAJ_FILE):
            with open(utils.TRAJ_FILE, "r") as f:
                self.gesture_trajectory_mapping = json.load(f)
        else:
            self.gesture_trajectory_mapping = {}
    
    def create_new_trajectory(self, gesture, duration_s=15):
        """
        Record a new trajectory and associate it with a gesture.

        :param gesture: The name of the gesture to associate the trajectory with.
        :param duration_s: Duration of the trajectory recording in seconds.
        """
        self._record_trajectory(duration_s)
        utils.run_command('python3 src/controller/utils/generate_trajectory.py my_timed_waypoints_yaw.csv traj.csv --pieces 5')
        print('New trajectory recorded')
        print('uploading trajectory...')
        header, dataTraj = utils.import_csv('traj.csv')
        self.gesture_trajectory_mapping.update({gesture: dataTraj})
        self._save_trajectories()
        print(f'DICTIONARY: {self.gesture_trajectory_mapping}')
        self.sound_effect(6)

    def _record_trajectory(self, duration_s):
        """
        Record drone position logs over time and save them to a CSV file.

        :param duration_s: Duration in seconds to record the trajectory.
        """
        from cflib.crazyflie.log import LogConfig

        lg_stab = LogConfig(name='Stabilizer', period_in_ms=500)
        for v in ['x', 'y', 'z', 'yaw']:
            lg_stab.add_variable(f'stateEstimate.{v}', 'float')

        timed_waypoints = {'t': [], 'x': [], 'y': [], 'z': [], 'yaw': []}

        for count in ['3', '2', '1']:
            print(count)
            self.sound_effect(3)
            time.sleep(1)
        print('Start recording...')
        self.sound_effect(6)

        with SyncLogger(self.scf, lg_stab) as logger:
            start_time = time.time()
            end_time = start_time + duration_s

            for log_entry in logger:
                ts, data, _ = log_entry
                t = time.time() - start_time
                for key in timed_waypoints:
                    if key != 't':
                        timed_waypoints[key].append(data[f'stateEstimate.{key}'])
                timed_waypoints['t'].append(t)
                if time.time() > end_time:
                    self.sound_effect(6)
                    utils.save_to_csv(timed_waypoints, 'my_timed_waypoints_yaw.csv')
                    print("CSV saved.")
                    break

    def _define_trajectory(self, trajectory_id, traj_data):
        """
        Define a trajectory in the Crazyflie memory.

        :param trajectory_id: Integer ID for the trajectory.
        :param traj_data: List of trajectory segments.
        """
        self.cf.high_level_commander.define_trajectory(trajectory_id, 0, len(traj_data))

    def _start_trajectory(self, trajectory_id: int, time_scale=1.0, relative=True):
        """
        Start a pre-defined trajectory.

        :param trajectory_id: ID of the trajectory to start.
        :param time_scale: Scale factor to slow down or speed up the trajectory.
        :param relative: If True, trajectory is interpreted relative to current position.
        """
        if self.move_enable:
            self.commander.start_trajectory(trajectory_id, time_scale, relative=relative)
        else:
            print("Start trajectory")

    def _run_sequence(self, trajectory_id, duration):
        """
        Run a trajectory sequence, initiating takeoff if not already flying.

        :param trajectory_id: ID of the trajectory.
        :param duration: Duration of the trajectory in seconds.
        """
        # if not self.is_flying:
            # utils.print_t("_run_sequence function before taking off")
            # self.takeoff(height=0.4, duration=2.0)
            # utils.print_t("_run_sequence function after taking off")
            # time.sleep(2.0)
        self.is_flying = True
        self._start_trajectory(trajectory_id, time_scale=1.0, relative=True)
        # Wait for trajectory to complete
        time.sleep(duration+1)  # Add buffer time

    
    def _run_sequence_and_search(self, trajectory_id, duration, obj_to_find, obj_detection_event, result_object_queue):
        """
        Run a trajectory sequence, initiating takeoff if not already flying, and in the meanwhile search for the object.

        :param trajectory_id: ID of the trajectory.
        :param duration: Duration of the trajectory in seconds.
        """
        # if not self.is_flying:
        #     utils.print_t("_run_sequence function before taking off")
        #     self.takeoff(height=0.4, duration=2.0)
        #     utils.print_t("_run_sequence function after taking off")
        #     time.sleep(2.0)
        self.is_flying = True
        self._start_trajectory(trajectory_id, time_scale=1.0, relative=True)

        # Check object detection queue
        if obj_to_find:
            iteration_start_time = time.time()
            while (time.time() - iteration_start_time) < duration:
                try:
                    obj_detection_event.set()
                    remaining_time = duration - (time.time() - iteration_start_time)
                    
                    detection = result_object_queue.get(timeout=1.0)  # Check every second
                    detected_obj = detection.categories[0].category_name
                    print(f'[DETECTION] Found object: {detected_obj}')
                    
                    if detected_obj == obj_to_find:
                        print(f'[SUCCESS] Object "{obj_to_find}" found')
                        if self.move_enable:
                            # self.go_to(x=0.0, y=0.0, z=0.8, yaw=0.0, duration=4.0)
                            time.sleep(4.0)
                        self.victory_motion()
                        return
                except queue.Empty:
                    continue
                    
            obj_detection_event.clear()

            self.no_motion()

    def _run_partial_sequence(self, base_trajectory_id, checkpoint_index, duration, relative=True):
        """
        Run a specific sub-trajectory.

        :param base_trajectory_id: Base ID of the trajectory.
        :param checkpoint_index: Index of the checkpoint/sub-trajectory.
        :param duration: Duration of the trajectory in seconds.
        :param relative: Whether to execute relative to current position (only for first segment).
        """
        if not self.is_flying:
            self.takeoff(height=0.4, duration=2.0)
            time.sleep(2.0)
            self.is_flying = True
        
        # Use the correct trajectory ID
        traj_id = base_trajectory_id + checkpoint_index
        print(f"[DEBUG] Starting trajectory ID {traj_id} (checkpoint {checkpoint_index}) - relative={relative}")
        
        self._start_trajectory(traj_id, time_scale=1.0, relative=relative)
        # Wait for trajectory to complete
        time.sleep(duration + 1.0)  # Add buffer time

    def _upload_trajectory(self, trajectory_id, trajectory):
        """
        Upload a trajectory to the drone and define it.

        :param trajectory_id: ID of the trajectory.
        :param trajectory: List of CSV-based trajectory rows.
        :return: Total duration of the trajectory.
        """
        trajectory_mem = self.cf.mem.get_mems(MemoryElement.TYPE_TRAJ)[0]
        trajectory_mem.trajectory = []
        total_duration = 0
        for row in trajectory:
            duration = float(row[0])
            x = Poly4D.Poly(list(map(float, row[1:9])))
            y = Poly4D.Poly(list(map(float, row[9:17])))
            z = Poly4D.Poly(list(map(float, row[17:25])))
            yaw_deg = list(map(float, row[25:33]))
            yaw_rad = [math.radians(c) for c in yaw_deg]
            yaw = Poly4D.Poly(yaw_rad)
            trajectory_mem.trajectory.append(Poly4D(duration, x, y, z, yaw))
            total_duration += duration
        if not trajectory_mem.write_data_sync():
            print('Upload failed.')
            sys.exit(1)
        self._define_trajectory(trajectory_id, trajectory_mem.trajectory)
        return total_duration
    
    def _upload_trajectory_multi(self, base_trajectory_id, trajectory, checkpoints=3):
        """
        Split and upload the full trajectory into multiple sub-trajectories,
        each assigned to a unique trajectory_id (base + i).

        :param base_trajectory_id: Base ID for the trajectory chunks.
        :param trajectory: Full list of CSV-based trajectory rows.
        :param checkpoints: Number of chunks to split the trajectory into.
        :return: List of durations for each sub-trajectory.
        """
        print(f"[DEBUG] Total trajectory rows: {len(trajectory)}")

        # 1. Split trajectory into N approximately equal chunks
        chunk_size = len(trajectory) // checkpoints
        remainder = len(trajectory) % checkpoints
        
        chunked_trajectories = []
        start_idx = 0
        
        for i in range(checkpoints):
            # Distribute remainder rows among first chunks
            current_chunk_size = chunk_size + (1 if i < remainder else 0)
            end_idx = start_idx + current_chunk_size
            
            chunk = trajectory[start_idx:end_idx]
            chunked_trajectories.append(chunk)
            start_idx = end_idx
        
        durations = []

        # 2. Upload each chunk as a separate trajectory
        for i, chunk in enumerate(chunked_trajectories):
            print(f"[DEBUG] Chunk {i} has {len(chunk)} rows")
            if len(chunk) == 0:
                print(f"[ERROR] Chunk {i} is empty!")
                continue
                
            traj_id = base_trajectory_id + i            
            trajectory_mem = self.cf.mem.get_mems(MemoryElement.TYPE_TRAJ)[0]
            trajectory_mem.trajectory = []

            chunk_duration = 0.0
            for row in chunk:
                d = float(row[0])
                x = Poly4D.Poly(list(map(float, row[1:9])))
                y = Poly4D.Poly(list(map(float, row[9:17])))
                z = Poly4D.Poly(list(map(float, row[17:25])))
                yaw_deg = list(map(float, row[25:33]))
                yaw_rad = [math.radians(c) for c in yaw_deg]
                yaw = Poly4D.Poly(yaw_rad)
                trajectory_mem.trajectory.append(Poly4D(d, x, y, z, yaw))
                chunk_duration += d

            if not trajectory_mem.write_data_sync():
                print(f'[ERROR] Upload failed for chunk {i} (trajectory_id={traj_id})')
                sys.exit(1)

            self._define_trajectory(traj_id, trajectory_mem.trajectory)
            print(f'[UPLOAD] Uploaded sub-trajectory {i} with ID {traj_id} and duration {chunk_duration:.2f}s')
            durations.append(chunk_duration)

        return durations

    def start_trajectory_with_checkpoints(self, gesture, result_object_queue, obj_to_find, obj_detection_event, checkpoints=3, step_duration=3.0, pause_at_iteration=10.0, relative=True):
        print('[BASIC_COMMANDS] Checkpoint-based trajectory command received')
        traj = self.gesture_trajectory_mapping.get(gesture)
        if traj is None:
            print(f'[ERROR] No trajectory mapped to gesture: {gesture}')
            return 0.0

        trajectory_id = 1  # Base ID for all sub-trajectories
        duration = self._upload_trajectory(trajectory_id, traj)
        total_duration = 0.0
        print(f'[UPLOAD] Trajectory uploaded, duration: {duration}')
        # total_duration = sum(durations)

        self._run_sequence_and_search(trajectory_id, duration, obj_to_find, obj_detection_event, result_object_queue)
            

    def start_trajectory(self, gesture, relative=True):
        """
        Start the trajectory associated with a gesture.

        :param gesture: Name of the gesture.
        :return: Duration of the executed trajectory.
        """
        print('[BASIC_COMMANDS] Start trajectory command received')
        traj = self.gesture_trajectory_mapping.get(gesture)
        # print(traj)
        trajectory_id = 1  # for now we overwrite the trajectory every time, so there is no more than 1 trajectory on the crazyflie
        duration = self._upload_trajectory(trajectory_id, traj)  # duration=around 15s
        print('Done! duration: ', duration)
        self._run_sequence(trajectory_id=1, duration=duration)
        return duration


    def start_sequence_trajectory(self, input_sequence, relative=True):
        """
        Start the trajectory associated with a gesture.

        :param gesture: Name of the gesture.
        :return: Duration of the executed trajectory.
        """
        print('[BASIC_COMMANDS] Start trajectory command received')
        for elem in input_sequence:
            traj = self.gesture_trajectory_mapping.get(elem)
            print(f"Trajectory mapped by {elem}")
            trajectory_id = 1  # for now we overwrite the trajectory every time, so there is no more than 1 trajectory on the crazyflie
            duration = self._upload_trajectory(trajectory_id, traj)  # duration=around 15s
            print('Done! duration: ', duration)
            self._run_sequence(trajectory_id=1, duration=duration)
            time.sleep(1)
        return duration

    def reset_kalman_estimator(self):
        """
        Reset and stabilize the Kalman filter used for position estimation.
        """
        self.cf.param.set_value('kalman.resetEstimation', '1')
        time.sleep(0.5)
        self.cf.param.set_value('kalman.resetEstimation', '0')
        time.sleep(1.0)
        print('Waiting for estimator to find position...')

        log_config = LogConfig(name='Kalman Variance', period_in_ms=500)
        log_config.add_variable('kalman.varPX', 'float')
        log_config.add_variable('kalman.varPY', 'float')
        log_config.add_variable('kalman.varPZ', 'float')

        var_y_history = [1000] * 10
        var_x_history = [1000] * 10
        var_z_history = [1000] * 10

        threshold = 0.001

        with SyncLogger(self.scf, log_config) as logger:
            for log_entry in logger:
                data = log_entry[1]

                var_x_history.append(data['kalman.varPX'])
                var_x_history.pop(0)
                var_y_history.append(data['kalman.varPY'])
                var_y_history.pop(0)
                var_z_history.append(data['kalman.varPZ'])
                var_z_history.pop(0)

                min_x = min(var_x_history)
                max_x = max(var_x_history)
                min_y = min(var_y_history)
                max_y = max(var_y_history)
                min_z = min(var_z_history)
                max_z = max(var_z_history)

                if (max_x - min_x) < threshold and (
                        max_y - min_y) < threshold and (
                        max_z - min_z) < threshold:
                    break

    def sound_effect(self, value):
        """Play a sound effect on the Crazyflie."""
        if self.connected:
            self.cf.param.set_value("sound.effect", value)

    def keep_active(self):
        """Keep the connection active."""
        pass

    def get_pose(self):
        """Get current pose - implement if needed."""
        pass

    # ───── SCREEN CENTER ACCESSORS (Optional) ─────
    @staticmethod
    def get_CENTER_SCREEN_X():
        """
        :return: X coordinate of the screen center used for object detection.
        """
        return CENTER_SCREEN_X

    @staticmethod
    def get_CENTER_SCREEN_Y():
        """
        :return: Y coordinate of the screen center used for object detection.
        """
        return CENTER_SCREEN_Y