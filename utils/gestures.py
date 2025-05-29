import numpy as np
import mediapipe as mp
from PIL import Image
import io

from mediapipe.framework.formats import landmark_pb2
from mediapipe.tasks import python
from mediapipe.tasks.python.vision import GestureRecognizer, GestureRecognizerOptions, RunningMode

# ─────────── Gesture + Action Definitions ───────────

class Gestures():
    """List of recognizable gesture labels."""
    THUMB_UP = "Thumb_Up"
    THUMB_DOWN = "Thumb_Down"
    I_LOVE_YOU = "ILoveYou"
    POINTING_UP = "Pointing_Up"
    VICTORY = "Victory"
    CLOSED_FIST = "Closed_Fist"
    OPEN_PALM = "Open_Palm"
    NONE = "None"

class Actions():
    """Possible commands mapped to gestures."""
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
    """Maps gestures to corresponding actions depending on control mode."""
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
        """Translate gesture to basic action."""
        return GesturesMapping.basic_gesture_to_action.get(gesture, f"[BASIC_MODE]: {Actions.NOT_DEFINED}")

    @staticmethod
    def function_translate_gesture(gesture):
        """Translate gesture to function-level action."""
        return GesturesMapping.function_gesture_to_action.get(gesture, f"[FUNCTION_MODE]: {Actions.NOT_DEFINED}")

# ─────────── UI Drawing Parameters ───────────
MARGIN = 10
FONT_SIZE = 1
FONT_THICKNESS = 1
HANDEDNESS_TEXT_COLOR = (88, 205, 54)

# ─────────── Gesture Recognition Worker Entry ───────────

def gesture_recognizer_function(stream_queue, result_queue, frame_buffer=None):
    """Run the gesture recognizer continuously from video stream input."""
    print("Here")
    model_path = "assets/gesture_recognizer.task"
    recognizer = MediapipeGestureRecognizer(stream_queue, result_queue, frame_buffer, model_path)
    recognizer.run()

# ─────────── Gesture Recognition Class ───────────

class MediapipeGestureRecognizer:
    def __init__(self, stream_queue, result_queue, frame_buffer, model_path, fps=15):
        self.stream_queue = stream_queue
        self.result_queue = result_queue
        self.frame_buffer = frame_buffer  # Shared frame buffer for visualization
        self.model_path = model_path
        self.timestamp = 0
        self.results = None

        # Configure MediaPipe GestureRecognizer
        self.options = GestureRecognizerOptions(
            base_options=python.BaseOptions(model_asset_path=self.model_path, delegate="GPU"),
            running_mode=RunningMode.LIVE_STREAM,
            result_callback=self.result_callback
        )

    def result_callback(self, result, output_image: mp.Image, timestamp_ms: int):
        """Store callback result for later processing in run loop."""
        self.results = result

    def draw_landmarks(self, image, detection_result):
        """Overlay hand landmarks and handedness info on frame."""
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
        """Main loop that reads frames and detects gestures."""
        with GestureRecognizer.create_from_options(self.options) as recognizer:
            while True:
                color_img = self.stream_queue.get()
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=color_img)
                self.timestamp += 1

                # Trigger async gesture recognition
                recognizer.recognize_async(mp_image, self.timestamp)

                current_frame = mp_image.numpy_view()
                if self.results:
                    # Draw landmarks on image
                    annotated_image = self.draw_landmarks(current_frame, self.results)

                    # Save frame to MJPEG buffer if provided
                    img = Image.fromarray(annotated_image)
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=85)
                    if self.frame_buffer is not None:
                        self.frame_buffer['frame'] = buf.getvalue()

                    if hasattr(self.results, "gestures"):
                        for gesture_list in self.results.gestures:
                            top_gesture = max(gesture_list, key=lambda g: g.score)
                            self.result_queue.put(top_gesture.category_name)

                    self.results = None