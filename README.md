# Drone-WO: Gesture-Based Drone Control with Real-Time Vision

**Drone-WO** is a modular drone control framework that enables **gesture-based interaction** with drones using **MediaPipe** for vision. It includes real-time gesture and object detection, polynomial trajectory execution, and live video streaming.

⚠️ Temporary note: Video streaming through the AI-deck is currently unavailable due to hardware issues. As a workaround, streaming has been replaced by a smartphone camera (e.g., via screen mirroring/OBS virtual camera). The rest of the system is unchanged.

## 🚀 Features

- ✅ Real-time gesture recognition (MediaPipe)
- ✅ Object detection with bounding box tracking
- ✅ Unified `RobotWrapper` interface for different drones
- ✅ Polynomial trajectory generation (minimum snap)
- ✅ Two modes: Basic Commands and Functional Controls

---

## 🛠️ Installation# Drone-WO: Gesture-Based Drone Control with Real-Time Vision

**Drone-WO** is a modular drone control framework that enables **gesture-based interaction** with drones using **MediaPipe** for vision. It includes real-time gesture and object detection, polynomial trajectory execution, and live video streaming.

⚠️ Temporary note: Video streaming through the AI-deck is currently unavailable due to hardware issues. As a workaround, streaming has been replaced by a smartphone camera (e.g., via screen mirroring/OBS virtual camera). The rest of the system is unchanged.

## 🚀 Features

- ✅ Real-time gesture recognition (MediaPipe)
- ✅ Object detection with bounding box tracking
- ✅ Unified `RobotWrapper` interface for different drones
- ✅ Polynomial trajectory generation (minimum snap)
- ✅ Two modes: Basic Commands and Functional Controls

---

## 🛠️ Installation

### 1. Clone the Repository

```bash
git clone https://christian_mariano-admin@bitbucket.org/neslabpolimi/drone-wo.git
cd drone-wo

```

### 2. Install Python Dependencies (to do)

```bash
pip install -r requirements.txt
```

## 🎮 How to Run

```bash
python3 src/main.py
```

This will:

- Launch gesture and object detection in parallel
- Start streaming video from the drone
- Listen for gestures and control the drone accordingly

---

### How to use with your Smartphone (Apple version)

1. Enable screen mirroring from pc with `uxplay -vs glimagesink`.
2. Connect phone and pc to same WiFi and turn on screen mirroring.
3. Open OBS and start virtual camera.
4. Run DroneWO and enjoy!

---

## ✋ Gesture Commands

### Basic Mode

| Gesture Sequence                                | Action                  | What it does                                                            |
| ----------------------------------------------- | ----------------------- | ----------------------------------------------------------------------- |
| 👍 Thumb Up                                     | Take Off                | Arms motors and climbs to safe hover altitude.                          |
| 👎 Thumb Down                                   | Land                    | Cancels tasks and performs a controlled landing.                        |
| ☝️ Pointing Up + Gesture for Trajectory         | Record New Trajectory   | Captures waypoints; saves raw + minimum-snap bound to that gesture key. |
| 🤟 I Love You + Gesture for Trajectory          | Start Trajectory        | Loads and executes the minimum-snap path for the chosen key.            |
| ✌️ Victory                                      | Victory Dance           | Runs a short, safe yaw/altitude routine.                                |
| ✊ Fist + 🖐️ Open Palm + ✊ Fist + 🖐️ Open Palm | Switch to Function Mode | Toggles mode to Function (debounced sequence).                          |

### Function Mode

| Gesture Sequence                                          | Action                   | What it does                                                                 |
| --------------------------------------------------------- | ------------------------ | ---------------------------------------------------------------------------- |
| 🤟 I Love You + Gesture for Trajectory + Object to Search | Search Object Trajectory | Follows the keyed path; when the object is detected, interrupts to track it. |
| ☝️ Pointing Up + Object                                   | Create New Point         | Saves current pose as a point associated with the object label.              |
| ✌️ Victory + Object                                       | Go to Point              | Plans and flies to a saved point for the object label.                       |
| ✊ Fist + 🖐️ Open Palm + ✊ Fist + 🖐️ Open Palm           | Switch to Basic Mode     | Toggles mode back to Basic; stops Function-only tasks.                       |

---

## 📦 Assets Folder

Place the following files in the `assets/` directory:

- `gesture_recognizer.task` (MediaPipe model)
- `ssd_mobilenet_v2_int8.tflite` (MediaPipe object model)
- `my_timed_waypoints_yaw.csv` (recorded trajectory)
- `traj.csv` (auto-generated optimized trajectory)

---

## 🧠 Extending to Other Drones

To add support for a different drone:

1. Subclass `RobotWrapper` in `robot_implementations/`
2. Implement required methods (`connect`, `takeoff`, `land`, etc.)
3. Replace `CrazyflieWrapper` with your custom class in `main.py`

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

---

# Documentation

docs directory that can be visualized by running `xdg-open docs/src/index.html` or directly through this link [https://ornate-pastelito-4bd35a.netlify.app/](https://ornate-pastelito-4bd35a.netlify.app/).

### 1. Clone the Repository

```bash
git clone https://christian_mariano-admin@bitbucket.org/neslabpolimi/drone-wo.git
cd drone-wo

```

### 2. Install Python Dependencies (to do)

```bash
pip install -r requirements.txt
```

## 🎮 How to Run

```bash
python3 src/main.py
```

This will:

- Launch gesture and object detection in parallel
- Start streaming video from the drone
- Listen for gestures and control the drone accordingly

---

### How to use with your Smartphone (Apple version)

1. Enable screen mirroring from pc with `uxplay -vs glimagesink`.
2. Connect phone and pc to same WiFi and turn on screen mirroring.
3. Open OBS and start virtual camera.
4. Run DroneWO and enjoy!

---

## ✋ Gesture Commands

### Basic Mode

| Gesture Sequence                                | Action                  | What it does                                                            |
| ----------------------------------------------- | ----------------------- | ----------------------------------------------------------------------- |
| 👍 Thumb Up                                     | Take Off                | Arms motors and climbs to safe hover altitude.                          |
| 👎 Thumb Down                                   | Land                    | Cancels tasks and performs a controlled landing.                        |
| ☝️ Pointing Up + Gesture for Trajectory         | Record New Trajectory   | Captures waypoints; saves raw + minimum-snap bound to that gesture key. |
| 🤟 I Love You + Gesture for Trajectory          | Start Trajectory        | Loads and executes the minimum-snap path for the chosen key.            |
| ✌️ Victory                                      | Victory Dance           | Runs a short, safe yaw/altitude routine.                                |
| ✊ Fist + 🖐️ Open Palm + ✊ Fist + 🖐️ Open Palm | Switch to Function Mode | Toggles mode to Function (debounced sequence).                          |

### Function Mode

| Gesture Sequence                                          | Action                   | What it does                                                                 |
| --------------------------------------------------------- | ------------------------ | ---------------------------------------------------------------------------- |
| 🤟 I Love You + Gesture for Trajectory + Object to Search | Search Object Trajectory | Follows the keyed path; when the object is detected, interrupts to track it. |
| ☝️ Pointing Up + Object                                   | Create New Point         | Saves current pose as a point associated with the object label.              |
| ✌️ Victory + Object                                       | Go to Point              | Plans and flies to a saved point for the object label.                       |
| ✊ Fist + 🖐️ Open Palm + ✊ Fist + 🖐️ Open Palm           | Switch to Basic Mode     | Toggles mode back to Basic; stops Function-only tasks.                       |

---

## 📦 Assets Folder

Place the following files in the `assets/` directory:

- `gesture_recognizer.task` (MediaPipe model)
- `ssd_mobilenet_v2_int8.tflite` (MediaPipe object model)
- `my_timed_waypoints_yaw.csv` (recorded trajectory)
- `traj.csv` (auto-generated optimized trajectory)

---

## 🧠 Extending to Other Drones

To add support for a different drone:

1. Subclass `RobotWrapper` in `robot_implementations/`
2. Implement required methods (`connect`, `takeoff`, `land`, etc.)
3. Replace `CrazyflieWrapper` with your custom class in `main.py`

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

---

## 🎥 Videos

### Video 1 – Record and Execute a Trajectory

Scenario: The user wants to record a new trajectory and then execute it.

- The user records a trajectory (using the **Pointing Up** gesture) and maps it to the **Victory** gesture.
- The user starts the recorded trajectory by showing the **I Love You** gesture followed by **Victory**.

### [▶️ Watch Video 1](videos/video1.mp4)

### Video 2 – Search for an Object Along a Trajectory

Scenario: The user wants to search for an object (e.g., a **mouse**) along a pre-recorded trajectory.

- The user records a trajectory (using the **Pointing Up** gesture) and maps it to **Victory**.
- The user switches from Basic → Function mode with: **Open Palm + Fist + Open Palm + Fist**.
- The user initiates the search with: **I Love You + Victory (trajectory) + Object (mouse)**.
- The drone follows the saved trajectory and repeats it until the object is found.
- Once the camera detects the object, the user can stop the search.

### [▶️ Watch Video 2](videos/video2.mp4)

---

### Video 3 – Asynchronous Interaction

Scenario: The user wants to interact with the drone asynchronously by pre-recording videos and playing them back later via smartphone.

- The user shows **Thumb Up** (takeoff), followed by **Thumb Down** (land).
- The user shows **Pointing Up + Victory** to create and save a trajectory.
- The drone’s response is not fully predictable as it replays pre-recorded commands asynchronously.

### [▶️ Watch Video 3](videos/video3.mp4)

---

# Documentation

docs directory that can be visualized by running `xdg-open docs/src/index.html` or directly through this link [https://ornate-pastelito-4bd35a.netlify.app/](https://ornate-pastelito-4bd35a.netlify.app/).
