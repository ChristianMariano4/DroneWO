# ───────────────────────────────────────────────────────────────
# Real-Time Object Recognition with MediaPipe and OpenCV
#
# This script implements a GPU-accelerated object detection pipeline
# using MediaPipe's `ObjectDetector`. Frames are retrieved from a
# stream queue, processed asynchronously, and displayed with
# bounding boxes and labels. An external event trigger allows
# conditional activation of detection.
#
# REFERENCE: https://github.com/google/mediapipe/issues/4448
# ───────────────────────────────────────────────────────────────

import os
import sys
import time
import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

# ─────────────────────── UI CONFIGURATION ───────────────────────

MARGIN = 10  
ROW_SIZE = 10  
FONT_SIZE = 1
FONT_THICKNESS = 1
TEXT_COLOR = (255, 0, 0) # Red color for object labels

# ─────────────────────── PROCESS ENTRY POINT ───────────────────────

def object_recognizer_function(stream_queue, result_queue, obj_detection_event):
    """
    Entrypoint for launching object recognition as a process/thread.

    :param stream_queue: Queue with incoming RGB frames (numpy arrays).
    :param result_queue: Queue to output detected object results.
    :param obj_detection_event: Multiprocessing event to toggle detection.
    """
    model_path = "assets/ssd_mobilenet_v2_int8.tflite"
    mp_object_recognizer = MediapipeObjectRecognizer(stream_queue, result_queue, obj_detection_event, model_path)
    mp_object_recognizer.run()

class MediapipeObjectRecognizer:
    """
    Handles real-time object detection using MediaPipe's ObjectDetector.
    Supports asynchronous inference and visual output with FPS display.
    """
    def __init__(self, stream_queue, result_queue, obj_detection_event, model_path, fps=15):
        """
        Initialize the recognizer and configure MediaPipe options.

        :param stream_queue: Queue with incoming frames.
        :param result_queue: Queue for detected object results.
        :param obj_detection_event: Event controlling detection state.
        :param model_path: Path to TFLite model.
        :param fps: Assumed frame rate for performance metrics.
        """
        self.stream_queue = stream_queue                  
        self.result_queue = result_queue                  
        self.obj_detection_event = obj_detection_event    
        self.model_path = model_path
        self.frame_delay = int(1000 / fps)
        self.latest_result = None
        self.fps_avg_frame_count = 10

        self.row_size = 20
        self.left_margin = 24
        self.text_color = (0, 0, 255)
        self.font_size = 1
        self.font_thickness = 1

        print("[ObjectRecognizer] PID:", os.getpid())

        # MediaPipe configuration with GPU support
        self.base_options = python.BaseOptions(model_asset_path=self.model_path, delegate="GPU")
        self.options = vision.ObjectDetectorOptions(
            base_options=self.base_options,
            running_mode=vision.RunningMode.LIVE_STREAM,
            score_threshold=0.5,
            result_callback=self.visualize_callback)
        self.detector = vision.ObjectDetector.create_from_options(self.options)
    
    def visualize_callback(self, result: vision.ObjectDetectorResult, output_image: mp.Image, timestamp_ms: int):
        """
        Callback function executed after asynchronous detection completes.

        :param result: Object detection result.
        :param output_image: Processed output image (unused).
        :param timestamp_ms: Time of frame capture.
        """
        self.latest_detection_result = result

    def draw_detections(image, detection_result) -> np.ndarray:
        """
        Draw bounding boxes and labels on detected objects.

        :param image: Input frame (numpy array).
        :param detection_result: MediaPipe detection result.
        :return: Annotated image with boxes and labels.
        """
        for detection in detection_result.detections:
            # Draw bounding_box
            bbox = detection.bounding_box
            start_point = bbox.origin_x, bbox.origin_y
            end_point = bbox.origin_x + bbox.width, bbox.origin_y + bbox.height
            cv2.rectangle(image, start_point, end_point, TEXT_COLOR, 3)

            # Prepare label
            category = detection.categories[0]
            category_name = category.category_name
            probability = round(category.score, 2)
            result_text = category_name + ' (' + str(probability) + ')'

            # Draw label
            text_location = (MARGIN + bbox.origin_x,
                            MARGIN + ROW_SIZE + bbox.origin_y)
            cv2.putText(image, result_text, text_location, cv2.FONT_HERSHEY_PLAIN,
                        FONT_SIZE, TEXT_COLOR, FONT_THICKNESS)

        return image
    
    def run(self):
        """
        Main loop: reads frames from stream, runs detection (if enabled),
        displays annotated video, and pushes results to result queue.
        """
        counter, fps = 0,0
        start_time = time.time()
        timestamp = 0

        with vision.ObjectDetector.create_from_options(self.options) as detector:
            while(True):
                timestamp += 1
                counter += 1

                # Get latest frame from video stream
                color_img = self.stream_queue.get()
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=color_img)

                # Send frame for async detection
                detector.detect_async(mp_image, counter)

                # Calculate the FPS
                if counter % self.fps_avg_frame_count == 0:
                    end_time = time.time()
                    fps = self.fps_avg_frame_count / (end_time - start_time)
                    start_time = time.time()

                # Convert image for drawing
                current_frame = mp_image.numpy_view()
                current_frame = cv2.cvtColor(current_frame, cv2.COLOR_RGB2BGR) 

                # Show the FPS
                fps_text = 'FPS = {:.1f}'.format(fps)
                text_location = (self.left_margin, self.row_size)

                # Process and draw detections if event is active
                if self.obj_detection_event.is_set() and self.latest_detection_result is not None:
                    for detection in self.latest_detection_result.detections:  # Push each detection to the queue
                        self.result_queue.put(detection)

                    annotated_image = self.draw_detections(current_frame, self.latest_detection_result)
                    cv2.putText(annotated_image, fps_text, text_location, cv2.FONT_HERSHEY_PLAIN,
                                self.font_size, self.text_color, self.font_thickness)
                    self.show_image("Detected_objects", annotated_image)
                    self.latest_detection_result = None
                else:
                    # Show raw video if no detection event is active
                    cv2.imshow('Self result is null', color_img)

                # Press 'q' to exit visualization
                if cv2.waitKey(5) & 0xFF == ord('q'):
                    print("Closing Camera Stream")
                    sys.exit(' Termino processo Mediapipe Object')

    
    @staticmethod
    def show_image(window_name, image):
        """
        Show an image in a resizable OpenCV window.

        :param window_name: Name of the window.
        :param image: Image to display.
        """
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(window_name, 800, 600)
        cv2.imshow(window_name, image)
        cv2.waitKey(1)