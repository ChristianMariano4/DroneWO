#REFERENCE: https://github.com/google/mediapipe/issues/4448

import os
import sys
import time
import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

# Constants for overlay text styling
MARGIN = 10  
ROW_SIZE = 10  
FONT_SIZE = 1
FONT_THICKNESS = 1
TEXT_COLOR = (255, 0, 0) # Red color for labels

def object_recognizer_function(stream_queue, result_queue, obj_detection_event):
    """Entry point for object detection process."""
    model_path = "assets/ssd_mobilenet_v2_int8.tflite"
    mp_object_recognizer = MediapipeObjectRecognizer(stream_queue, result_queue, obj_detection_event, model_path)
    mp_object_recognizer.run()

class MediapipeObjectRecognizer:
    """Class to handle real-time object recognition using MediaPipe."""
    def __init__(self, stream_queue, result_queue, obj_detection_event, model_path, fps=15):
        self.stream_queue = stream_queue                    # Input video frame queue
        self.result_queue = result_queue                    # Output detected object queue
        self.obj_detection_event = obj_detection_event      # Event trigger for when to detect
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

        # Configure the object detector with GPU acceleration
        self.base_options = python.BaseOptions(model_asset_path=self.model_path, delegate="GPU")
        self.options = vision.ObjectDetectorOptions(
            base_options=self.base_options,
            running_mode=vision.RunningMode.LIVE_STREAM,
            score_threshold=0.5,
            result_callback=self.visualize_callback)
        self.detector = vision.ObjectDetector.create_from_options(self.options)
    
    def visualize_callback(self, result: vision.ObjectDetectorResult, output_image: mp.Image, timestamp_ms: int):
        """Callback function that stores the latest detection result."""
        self.latest_detection_result = result

    def draw_detections(image, detection_result) -> np.ndarray:
        """
        Draw bounding boxes and labels on the detected objects.
        Returns the annotated image.
        """
        for detection in detection_result.detections:
            # Draw bounding_box
            bbox = detection.bounding_box
            start_point = bbox.origin_x, bbox.origin_y
            end_point = bbox.origin_x + bbox.width, bbox.origin_y + bbox.height
            cv2.rectangle(image, start_point, end_point, TEXT_COLOR, 3)

            # Draw label and score
            category = detection.categories[0]
            category_name = category.category_name
            probability = round(category.score, 2)
            result_text = category_name + ' (' + str(probability) + ')'
            text_location = (MARGIN + bbox.origin_x,
                            MARGIN + ROW_SIZE + bbox.origin_y)
            cv2.putText(image, result_text, text_location, cv2.FONT_HERSHEY_PLAIN,
                        FONT_SIZE, TEXT_COLOR, FONT_THICKNESS)

        return image
    
    def run(self):
        """Main loop that processes incoming video frames and performs detection."""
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
        """Display image in resizable OpenCV window."""
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(window_name, 800, 600)
        cv2.imshow(window_name, image)
        cv2.waitKey(1)