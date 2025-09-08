"""
───────────────────────────────────────────────────────────────
Abstract Interface for Drone Wrappers

This module defines a platform-independent interface for controlling
drones and robots, supporting flight commands, trajectory execution,
video streaming, and feedback mechanisms.

All concrete robot wrappers (e.g., for Tello or Crazyflie) must 
subclass `RobotWrapper` and implement all abstract methods defined here.
This enables high-level planners to interact with different robots
through a unified API.
───────────────────────────────────────────────────────────────
"""


from abc import ABC, abstractmethod
from enum import Enum

class RobotType(Enum):
    """
    Enumeration of supported robot (drone) types.
    """
    TELLO = "tello"
    CRAZYFLIE = "crazyflie"

class RobotWrapper(ABC):
    """
    Abstract Base Class (ABC) for all drone/robot wrappers.

    This class defines a unified interface to support different drone platforms
    such as DJI Tello or Crazyflie. It provides abstract methods for flight control,
    trajectory execution, streaming, and internal state management.
    
    Concrete subclasses must implement all abstract methods.
    """
    def __init__(self, move_enable=False):
        """
        Initialize base robot state.

        :param move_enable: If True, the drone executes real movement commands.
                            If False, it may simulate motion.
        """
        self.move_enable = move_enable          # Controls whether movement is real or simulated
        self.is_flying = False                  # Indicates if the drone has taken off
        self.running = True                     # Main control loop status flag
        self.connected = False                  # Whether the drone is currently connected
        self.gesture_trajectory_mapping = {}    # Maps gestures to recorded trajectories
        self.object_to_point = {}               # Maps objects to point in 3D space


    # ─────────────────────── STATE ACCESSORS ───────────────────────

    def set_running(self, value):
        """Set the control loop running status."""
        self.running = value

    def get_running(self) -> bool:
        """Get the control loop running status."""
        return self.running

    def set_is_flying(self, value: bool):
        """Update the flying state."""
        self.is_flying = value
    
    def get_is_flying(self) -> bool:
        """Check if the drone is in flight."""
        return self.is_flying

    def set_move_enable(self, value: bool):
        """Enable or disable physical movement execution."""
        self.move_enable = value

    def get_move_enable(self) -> bool:
        """Return whether physical movement is enabled."""
        return self.move_enable

    def get_trajectory(self, gesture) -> list:
        """Return trajectory mapped by given gesture"""
        return self.gesture_trajectory_mapping.get(gesture)

    def get_gesture_trajectory_mapping(self) -> dict:
        """Return the dictonary of gesture-trajectory mapping"""
        return self.gesture_trajectory_mapping
    
    @abstractmethod
    def get_scf(self):
        pass
        
    
    # ─────────────────────── STATIC PROPERTIES ───────────────────────

    @staticmethod
    @abstractmethod
    def get_CENTER_SCREEN_X(): 
        """
        Return the center X coordinate of the drone's video frame.
        Used for object tracking.
        """
        pass 
            
    @staticmethod
    @abstractmethod
    def get_CENTER_SCREEN_Y(): 
        """
        Return the center Y coordinate of the drone's video frame.
        Used for object tracking.
        """
        pass

    # ─────────────────────── CONNECTION ───────────────────────

    @abstractmethod
    def connect(self): 
        """Establish a connection to the drone."""
        pass

    @abstractmethod
    def disconnect(self): 
        """Close the connection to the drone."""
        pass

    @abstractmethod
    def keep_active(self): 
        """
        Keeps the drone 'awake' or responsive.
        May include heartbeats.
        """
        pass

    # ─────────────────────── FLIGHT CONTROL ───────────────────────

    @abstractmethod
    def takeoff(self, height: float, duration: float): 
        """
        Initiate takeoff to a specified height within a given duration.

        :param height: Desired height in centimeters/meters.
        :param duration: Time duration for ascent.
        """
        pass

    @abstractmethod
    def land(self, height: float, duration: float): 
        """
        Land the drone by descending to the ground.

        :param height: Distance to descend.
        :param duration: Time duration for descent.
        """
        pass

    @abstractmethod
    def move_forward(self, distance: int):
        """Move the drone forward by a given distance."""
        pass
    
    @abstractmethod
    def move_backward(self, distance: int):
        """Move the drone backward by a given distance."""
        pass
    
    @abstractmethod
    def move_left(self, distance: int):
        """Move the drone left by a given distance."""
        pass

    @abstractmethod
    def move_right(self, distance: int):
        """Move the drone right by a given distance."""
        pass
    
    @abstractmethod
    def move_up(self, distance: int):
        """Move the drone up by a given distance."""
        pass
    
    @abstractmethod
    def move_down(self, distance: int):
        """Move the drone down by a given distance."""
        pass

    @abstractmethod
    def turn_ccw(self, degree: int):
        """Rotate the drone counter-clockwise by a given angle."""
        pass

    @abstractmethod
    def turn_cw(self, degree: int):
        """Rotate the drone clockwise by a given angle."""
        pass

    @abstractmethod
    def go_to(self, x, y, z, yaw, duration, relative=True): 
        """
        Move the drone to a specific (x, y, z, yaw) position.

        :param x, y, z: Target coordinates.
        :param yaw: Orientation angle.
        :param duration: Duration of the movement.
        :param relative: If True, movement is relative to current pose.
        """
        pass

    @abstractmethod
    def reset_kalman_estimator(self): 
        """
        Reset internal position/state estimation filters (e.g., Kalman).
        Useful after erratic motion or in case of drift.
        """
        pass

    # ─────────────────────── TRAJECTORY CONTROL ───────────────────────

    @abstractmethod
    def create_new_trajectory(self, gesture, duration_s=15): 
        """
        Create a trajectory by recording a list of points and map it to a given gesture.

        :param gesture: gesture to associate with the trajectory.
        :param duration_s: List of points or steps.
        """
        pass

    @abstractmethod
    def start_trajectory_with_checkpoints(self, gesture, result_object_queue, obj_to_find, obj_detection_event, checkpoints=3, step_duration=3.0, pause_at_checkpoint=10.0, relative=True):
        """
        Start the trajectory associated with a gesture in a checkpoint-based manner.
        At each checkpoint, pause to allow for object recognition via external webcam.

        :param gesture: Name of the gesture.
        :param checkpoints: Number of steps (waypoints) to divide the trajectory into.
        :param step_duration: Duration to fly between each checkpoint.
        :param relative: True if trajectory starts from current drone position
        :return: Duration of the executed trajectory.
        """
        pass

    @abstractmethod
    def start_trajectory(self, gesture, relative=True):
        """
        Execute the trajectory mapped by given gesture.

        :param gesture: The gesture of the trajectory to run.
        :param relative: Whether to execute relative to current position.
        """
        pass


    @abstractmethod
    def start_sequence_trajectory(self, input_list, relative=True):
        """
        Execute the trajectory mapped by given gesture.

        :param gesture: The gesture of the trajectory to run.
        :param relative: Whether to execute relative to current position.
        """
        pass

     # ─────────────────────── SPECIAL MOTIONS ───────────────────────

    @abstractmethod
    def no_motion(self, duration: float): 
        """
        Stay idle (no motion) for a given duration.
        """
        pass

    @abstractmethod
    def victory_motion(self, duration: float): 
        """
        Perform a predefined "celebratory" motion to signal success.
        """
        pass

    # ─────────────────────── STREAMING ───────────────────────

    @abstractmethod
    def start_stream(self): 
        """Start the video stream from the drone's onboard camera."""
        pass

    @abstractmethod
    def stop_stream(self): 
        """Stop the video stream."""
        pass

    @abstractmethod
    def get_frame_reader(self):
        """
        Return a frame reader object that provides access to the video frames.
        """
        pass

    # ─────────────────────── FEEDBACK ───────────────────────

    @abstractmethod
    def sound_effect(self, value):
        """
        Trigger a feedback sound or tone, if the platform supports it.

        :param value: Identifier of sound.
        """
        pass