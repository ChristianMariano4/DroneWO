from abc import ABC, abstractmethod
from enum import Enum

class RobotType(Enum):
    TELLO = "tello"
    CRAZYFLIE = "crazyflie"

class RobotWrapper(ABC):
    """
    Abstract base class for wrapping different robot types (e.g., Tello, Crazyflie).
    Defines the common interface expected for drone operation and command execution.
    """
    def __init__(self, move_enable=False):
        """
        Initialize base wrapper state.

        :param move_enable: If True, drone will actually execute movement commands.
        """
        self.move_enable = move_enable # Flag to enable/disable physical movement
        self.is_flying = False # True once the drone has taken off
        self.running = True # Main control loop flag
        self.connected = False # True if the drone is connected

    # ─────────────────────── STATE ACCESSORS ───────────────────────

    def set_running(self, value):
        self.running = value

    def get_running(self):
        return self.running
    
    def get_is_flying(self):
        return self.is_flying
    
    def set_is_flying(self, value: bool):
        self.is_flying = value

    def get_move_enable(self):
        return self.move_enable
    
    def set_move_enable(self, value: bool):
        self.move_enable = value

    # ─────────────────────── STATIC PROPERTIES ───────────────────────

    @staticmethod
    @abstractmethod
    def get_CENTER_SCREEN_X(): 
        """Return center X coordinate of the screen, used for object detection."""
        pass
            
    @staticmethod
    @abstractmethod
    def get_CENTER_SCREEN_Y(): 
        """Return center Y coordinate of the screen, used for object detection."""
        pass

    # ─────────────────────── CONNECTION ───────────────────────

    @abstractmethod
    def connect(self): 
        """Establish connection with the drone."""
        pass

    @abstractmethod
    def disconnect(self): 
        """Terminate connection with the drone."""
        pass

    @abstractmethod
    def keep_active(self): 
        """Optionally implement logic to keep the drone from idling or timing out."""
        pass

    # ─────────────────────── FLIGHT CONTROL ───────────────────────

    @abstractmethod
    def takeoff(self, height: float, duration: float): 
        pass

    @abstractmethod
    def land(self, height: float, duration: float): 
        pass

    @abstractmethod
    def move_forward(self, distance: int):
        pass
    
    @abstractmethod
    def move_backward(self, distance: int):
        pass
    
    @abstractmethod
    def move_left(self, distance: int):
        pass

    @abstractmethod
    def move_right(self, distance: int):
        pass
    
    @abstractmethod
    def move_up(self, distance: int):
        pass
    
    @abstractmethod
    def move_down(self, distance: int):
        pass

    @abstractmethod
    def turn_ccw(self, degree: int):
        pass

    @abstractmethod
    def turn_cw(self, degree: int):
        pass

    @abstractmethod
    def go_to(self, x, y, z, yaw, duration, relative=True): 
        pass

    @abstractmethod
    def reset_kalman_estimator(self): 
        pass

    # ─────────────────────── TRAJECTORY CONTROL ───────────────────────

    @abstractmethod
    def define_trajectory(self, trajectory_id: int, traj_data: list): 
        pass

    @abstractmethod
    def upload_trajectory(self, trajectory_id, trajectory):
        pass

    @abstractmethod
    def start_trajectory(self, trajectory_id: int, relative=True): 
        pass

    @abstractmethod
    def record_trajectory(self, duration_s): 
        pass

    @abstractmethod
    def run_sequence(drone, trajectory_id, duration):
        """Run a trajectory sequence. Must take off if not flying."""
        pass

     # ─────────────────────── SPECIAL MOTIONS ───────────────────────

    @abstractmethod
    def no_motion(self, duration: float): 
        pass

    @abstractmethod
    def victory_motion(self, duration: float): 
        pass

    # ─────────────────────── STREAMING ───────────────────────

    @abstractmethod
    def start_stream(self): 
        pass

    @abstractmethod
    def stop_stream(self): 
        pass

    @abstractmethod
    def get_frame_reader(self): 
        pass

    # ─────────────────────── FEEDBACK ───────────────────────

    @abstractmethod
    def sound_effect(self, value): 
        pass