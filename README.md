# Drone-WO: Gesture-Based Drone Control with Real-Time Vision

**Drone-WO** is a modular drone control framework that enables **gesture-based interaction** with drones using **MediaPipe** for vision. It includes real-time gesture and object detection, polynomial trajectory execution, and live video streaming.

---

## 🚀 Features

- ✅ Real-time gesture recognition (MediaPipe)
- ✅ Object detection with bounding box tracking
- ✅ Unified `RobotWrapper` interface for different drones
- ✅ Polynomial trajectory generation (minimum snap)
- ✅ Web video feed via MJPEG Flask server
- ✅ Two modes: Basic Commands and Functional Controls
- ✅ Easily extendable for other drone platforms

---

## 🛠️ Installation

### 1. Clone the Repository

```bash
git clone https://christian_mariano-admin@bitbucket.org/neslabpolimi/drone-wo.git
cd drone-wo

```

### 2. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 3. System Requirements

- Python 3.8+
- OpenCV (`opencv-python`)
- MediaPipe (with GPU support)
- djitellopy / cflib
- ffmpeg (optional, for MediaPipe streaming)

---

## 🎮 How to Run

```bash
python3 src/main.py
```

This will:

- Launch gesture and object detection in parallel
- Start streaming video from the drone
- Open an MJPEG server at: [http://localhost:5000](http://localhost:5000/)
- Listen for gestures and control the drone accordingly

---

### How to use with DJI Osmo Pocket

1. Enable screen mirroring from pc with `uxplay -vs glimagesink`
2. Connect phone with cable to pc and turn on screen mirroring
3. Turn on DJI Osmo Pocket and connect with phone
4. Open OBS and start virtual camera

## ✋ Gesture Commands

| Gesture          | Basic Mode Action     | Functional Mode Action |
| ---------------- | --------------------- | ---------------------- |
| 👍 Thumb Up      | Take Off              | –                      |
| 👎 Thumb Down    | Land                  | –                      |
| 🤟 I Love You    | Start Trajectory      | Search Object          |
| ☝️ Pointing Up   | Record New Trajectory | Take Photo             |
| ✌️ Victory       | Victory Dance         | –                      |
| ✊ Fist (toggle) | Switch Mode (with 🖐) | Switch Mode (with 🖐)  |

---

## 🎯 Trajectory Recording & Execution

1. Show **Pointing Up** to record a new trajectory in basic mode.
2. Then show a unique gesture to associate with it (e.g. ✌️).
3. Later, replay the trajectory by showing **I Love You**, then the same gesture.
4. Switch to functional mode and start searching an object by showing **I Love You**, followed by gesture used to record trajectory plus object to search.

---

## 📦 Assets Folder

Place the following files in the `assets/` directory:

- `gesture_recognizer.task` (MediaPipe model)
- `ssd_mobilenet_v2_int8.tflite` (MediaPipe object model)
- `my_timed_waypoints_yaw.csv` (optional: recorded trajectory)
- `traj.csv` (auto-generated optimized trajectory)

---

## 🌐 Live MJPEG Feed

Once the system is running, view the live video stream at:

```
http://localhost:5000/
```

---

## 🧠 Extending to Other Drones

To add support for a different drone:

1. Subclass `RobotWrapper` in `robot_implementations/`
2. Implement required methods (`connect`, `takeoff`, `land`, etc.)
3. Replace `TelloWrapper` with your custom class in `main.py`

---

## 🧩 How the Implementation Works

The Drone-WO system is based on **multiprocessing**, **modular drone control**, and **vision-based gesture detection**.

### 1. Initialization (`main.py`)

- Sets up inter-process **queues** and **event flags**.
- Starts:
  - `gesture_recognizer_function`: for detecting hand gestures.
  - `object_recognizer_function`: for detecting objects when triggered.
- Initializes the drone via `TelloWrapper`.

### 2. Gesture Recognition

- Uses **MediaPipe's GestureRecognizer**.
- Interprets gestures like 👍, ✌️, 🤟.
- Maps gestures to drone commands via `GesturesMapping`.
- Sends commands to a shared queue.

### 3. Object Detection

- Uses MediaPipe's object detector.
- Detected objects are sent via `result_object_queue` for further action.

### 4. Drone Abstraction with `RobotWrapper`

- Defines platform-independent interface: `connect()`, `takeoff()`, `land()`, etc.
- `TelloWrapper` implements this for DJI Tello via `djitellopy`.
- Can be subclassed for other drones (e.g. Crazyflie).

### 5. Command Loop (`robot_commander.py`)

- Interprets gestures and acts based on current mode:
  - **Basic Mode**: takeoff, land, record/play trajectories.
  - **Functional Mode**: object recognition during flight.
- Gesture sequence (🖐 ✊ 🖐 ✊) toggles modes.
- Object tracking interrupts trajectory to focus on target.

### 6. Trajectory Handling

- Waypoints are recorded live and saved as CSV.
- `generate_trajectory.py` generates minimum-snap polynomial trajectory.
- Trajectories are linked to gestures for fast replay.

### 7. MJPEG Streaming (Flask)

- Streams video feed from the drone to `http://localhost:5000`.
- Helps with debugging and live monitoring.

# Documentation

# Documentation

docs directory that can be visualized by running `xdg-open docs/src/index.html` or directly through this link [https://ornate-pastelito-4bd35a.netlify.app/](https://ornate-pastelito-4bd35a.netlify.app/).
