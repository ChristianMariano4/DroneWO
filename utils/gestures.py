# ───────────────────────────────────────────────────────────────
# Real-Time Gesture Recognition Using MediaPipe
#
# This module implements a gesture recognition pipeline using 
# MediaPipe's `GestureRecognizer` with GPU acceleration.
# It receives frames via a stream queue, detects hand gestures
# asynchronously, and maps them to predefined drone actions.
#
# Recognized gestures are translated into drone control commands 
# based on the current mode (basic or functional), enabling a 
# natural human-drone interaction interface.
# ───────────────────────────────────────────────────────────────

import numpy as np
import mediapipe as mp
from PIL import Image
import io

from mediapipe.framework.formats import landmark_pb2
from mediapipe.tasks import python
from mediapipe.tasks.python.vision import GestureRecognizer, GestureRecognizerOptions, RunningMode

# ─────────────────────── GESTURE & ACTION ENUMS ───────────────────────

class Gestures():
    """
    Enumeration of gestures that the MediaPipe model can recognize.
    These labels must match those in the gesture recognizer model.
    """
    THUMB_UP = "Thumb_Up"
    THUMB_DOWN = "Thumb_Down"
    I_LOVE_YOU = "ILoveYou"
    POINTING_UP = "Pointing_Up"
    VICTORY = "Victory"
    CLOSED_FIST = "Closed_Fist"
    OPEN_PALM = "Open_Palm"
    NONE = "None"

class Actions():
    """
    Enumeration of drone control actions mapped from recognized gestures.
    Actions are divided by operating mode (basic or functional).
    """
    # Basic mode actions
    TAKE_OFF = "take_off",
    LAND = "land"
    START_TRAJECTORY = "start_trajectory",
    RECORD_TRAJECTORY = "record_trajectory",
    VICTORY = "victory",
    
    # Function mode actions
    SEARCH_TRAJECTORY = "search_trajectory",
    TAKE_PHOTO = "take_photo",

    # Shared
    NOT_DEFINED = "not_defined"

class GesturesMapping:
    """
    Maps gestures to specific drone actions depending on the selected mode.
    Provides two static methods to resolve a gesture in either basic or functional control mode.
    """
    
    # Mapping for basic flight commands
    basic_gesture_to_action = {
        Gestures.THUMB_UP: Actions.TAKE_OFF,
        Gestures.THUMB_DOWN: Actions.LAND,
        Gestures.I_LOVE_YOU: Actions.START_TRAJECTORY,
        Gestures.POINTING_UP: Actions.RECORD_TRAJECTORY,
        Gestures.VICTORY: Actions.VICTORY,
        Gestures.CLOSED_FIST: Actions.NOT_DEFINED
    }

    # Mapping for functional commands
    function_gesture_to_action = {
        Gestures.I_LOVE_YOU: Actions.SEARCH_TRAJECTORY,
        Gestures.POINTING_UP: Actions.TAKE_PHOTO,
        Gestures.THUMB_UP: Actions.NOT_DEFINED,
        Gestures.THUMB_DOWN: Actions.NOT_DEFINED,
        Gestures.VICTORY: Actions.NOT_DEFINED,
        Gestures.CLOSED_FIST: Actions.NOT_DEFINED
    }


    @staticmethod
    def basic_translate_gesture(gesture):
        """Return the corresponding action in BASIC mode for a gesture."""
        return GesturesMapping.basic_gesture_to_action.get(gesture, f"[BASIC_MODE]: {Actions.NOT_DEFINED}")

    @staticmethod
    def function_translate_gesture(gesture):
        """Return the corresponding action in FUNCTIONAL mode for a gesture."""
        return GesturesMapping.function_gesture_to_action.get(gesture, f"[FUNCTION_MODE]: {Actions.NOT_DEFINED}")

# ─────────────────────── DRAWING CONFIG ───────────────────────

MARGIN = 10
FONT_SIZE = 1
FONT_THICKNESS = 1
HANDEDNESS_TEXT_COLOR = (88, 205, 54)

# ─────────────────────── WORKER FUNCTION ENTRYPOINT ───────────────────────

def gesture_recognizer_function(stream_queue, result_queue, frame_buffer=None):
    """
    Entry function to launch gesture recognition from a separate process or thread.

    :param stream_queue: Queue from which video frames are received.
    :param result_queue: Queue to output recognized gestures.
    :param frame_buffer: Optional shared memory to hold annotated frames (JPEG).
    """
    # print("Here")
    model_path = "assets/gesture_recognizer.task"
    recognizer = MediapipeGestureRecognizer(stream_queue, result_queue, frame_buffer, model_path)
    recognizer.run()

# ─────────── Gesture Recognition Class ───────────

class MediapipeGestureRecognizer:
    """
    Wrapper class for real-time gesture recognition using MediaPipe's pre-trained models.
    Processes incoming video frames from a stream queue, annotates them,
    and pushes gesture results to a result queue.
    """
    def __init__(self, stream_queue, result_queue, frame_buffer, model_path, fps=15):
        """
        Initialize the gesture recognizer with model and streaming settings.

        :param stream_queue: Queue of incoming frames (as numpy arrays).
        :param result_queue: Queue to send back recognized gestures.
        :param frame_buffer: Shared dictionary for visual MJPEG output (optional).
        :param model_path: Path to MediaPipe `.task` model file.
        :param fps: Frames per second.
        """
        self.stream_queue = stream_queue
        self.result_queue = result_queue
        self.frame_buffer = frame_buffer
        self.model_path = model_path
        self.timestamp = 0
        self.results = None

        # Initialize MediaPipe GestureRecognizer in live stream mode
        self.options = GestureRecognizerOptions(
            base_options=python.BaseOptions(model_asset_path=self.model_path, delegate="GPU"),
            running_mode=RunningMode.LIVE_STREAM,
            result_callback=self.result_callback
        )

    def result_callback(self, result, output_image: mp.Image, timestamp_ms: int):
        """
        Callback triggered when a gesture recognition result is available.

        :param result: Recognition result containing gestures and landmarks.
        :param output_image: Optional processed image (not used directly).
        :param timestamp_ms: Timestamp of the processed frame.
        """
        self.results = result

    def draw_landmarks(self, image, detection_result):
        """
        Draw landmarks and handedness labels on the given image.

        :param image: Input RGB frame as numpy array.
        :param detection_result: MediaPipe result with landmarks and handedness.
        :return: Annotated image.
        """
        hand_landmarks_list = detection_result.hand_landmarks
        handedness_list = detection_result.handedness
        annotated_image = np.copy(image)

        for idx, hand_landmarks in enumerate(hand_landmarks_list):
            handedness = handedness_list[idx]

            # Prepare landmark data for drawing
            proto = landmark_pb2.NormalizedLandmarkList()
            proto.landmark.extend([
                landmark_pb2.NormalizedLandmark(x=lm.x, y=lm.y, z=lm.z)
                for lm in hand_landmarks
            ])

            # Draw hand skeleton and handedness label
            mp.solutions.drawing_utils.draw_landmarks(
                annotated_image,
                proto,
                mp.solutions.hands.HAND_CONNECTIONS,
                mp.solutions.drawing_styles.get_default_hand_landmarks_style(),
                mp.solutions.drawing_styles.get_default_hand_connections_style())

            height, width, _ = annotated_image.shape
            x_coords = [lm.x for lm in hand_landmarks]
            y_coords = [lm.y for lm in hand_landmarks]
            text_x = int(min(x_coords) * width)
            text_y = int(min(y_coords) * height) - MARGIN

            cv2_text = f"{handedness[0].category_name}"
            # use PIL here to add text if needed (optional)

        return annotated_image

    def run(self):
        """
        Run the continuous gesture recognition loop.
        Frames are read from the stream queue and processed asynchronously.
        Gesture results are placed into the result queue.
        Annotated images are optionally stored in the shared frame buffer.
        """
        with GestureRecognizer.create_from_options(self.options) as recognizer:
            while True:
                # Read next video frame (numpy array)
                color_img = self.stream_queue.get()
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=color_img)
                self.timestamp += 1

                # Trigger asynchronous recognition
                recognizer.recognize_async(mp_image, self.timestamp)

                # Process current image if results are available
                current_frame = mp_image.numpy_view()
                if self.results:
                    # Process current image if results are available
                    annotated_image = self.draw_landmarks(current_frame, self.results)

                    # Convert to JPEG for streaming
                    img = Image.fromarray(annotated_image)
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=85)
                    if self.frame_buffer is not None:
                        self.frame_buffer['frame'] = buf.getvalue()

                    # Extract top gesture result (by highest score)
                    if hasattr(self.results, "gestures"):
                        for gesture_list in self.results.gestures:
                            top_gesture = max(gesture_list, key=lambda g: g.score)
                            self.result_queue.put(top_gesture.category_name)

                    self.results = None