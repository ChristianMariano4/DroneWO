"""
───────────────────────────────────────────────────────────────
Utility Functions for CSV Handling, Logging, and Shell Commands

This module provides helper functions for:
- Saving and loading time-stamped trajectory data via CSV
- Logging and user input with timestamped prefixes
- Executing shell commands with real-time feedback

These utilities are useful for debugging, data logging,
and external tool integration within the drone-wo system.
───────────────────────────────────────────────────────────────
"""


import csv
import datetime
import subprocess

# ─────────────────────── TRAJECTORIES ───────────────────────

TRAJ_FILE = "gesture_trajectories.json"
OBJ_TO_POINT_FILE = "objects_points.json"
OBJ_TO_POINT_FILE_RELATIVE = "objects_points_relative.json"


# ─────────────────────── CSV UTILITIES ───────────────────────

def save_to_csv(timed_waypoints, filename):
    """
    Save a dictionary of time-stamped waypoints to a CSV file.

    :param timed_waypoints: Dictionary with keys 't', 'x', 'y', 'z', 'yaw'.
                            Each key maps to a list of float values.
    :param filename: Output CSV file path.
    """
    with open(filename, 'w', newline='') as csvfile:
        fieldnames = ['t', 'x', 'y', 'z', 'yaw']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        for i in range(len(timed_waypoints['x'])):
            writer.writerow({'t': timed_waypoints['t'][i],
                            'x': timed_waypoints['x'][i],
                            'y': timed_waypoints['y'][i],
                            'z': timed_waypoints['z'][i],
                            'yaw': timed_waypoints['yaw'][i],
                            })
            
def import_csv(filename):
    """
    Import a CSV file and return its header and data content.

    :param filename: Path to the CSV file.
    :return: Tuple (header, data)
             - header: list of column names.
             - data: list of rows, each row is a list of floats.
    """
    data = []
    with open(filename, 'r', newline='') as csvfile:
        reader = csv.reader(csvfile)
        header = next(reader)
        for row in reader:
            data.append([float(value) for value in row])
    return header, data

# ─────────────────────── LOGGING & TIMESTAMP UTILS ───────────────────────

def print_t(*args, **kwargs):
    """
    Print a message to stdout with a timestamp prefix.

    :param args: Positional arguments to print.
    :param kwargs: Keyword arguments passed to the print() function.
    """
    # Get the current timestamp
    current_time = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
    
    # Use built-in print to display the timestamp followed by the message
    print(f"[{current_time}]", *args, **kwargs)

def input_t(literal):
    """
    Prompt the user for input with a timestamp prefix.

    :param literal: Prompt string to show.
    :return: Input string entered by the user.
    """
    # Get the current timestamp
    current_time = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
    
    # Use built-in print to display the timestamp followed by the message
    return input(f"[{current_time}] {literal}")

# ─────────────────────── SHELL COMMANDS ───────────────────────

def run_command(command):
    """
    Execute a shell command and print its output and error (if any).

    :param command: Shell command string to execute.
    """
    print("Running command:", command)
    
    try:
        result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=True)
        print("Command output:")
        print(result.stdout)
        if result.stderr:
            print("Command errors:")
            print(result.stderr)
    
    except subprocess.CalledProcessError as e:
        print(f"Command failed with return code {e.returncode}")
        print("Error output:")
        print(e.stderr)
        print("Full command output:")
        print(e.output)