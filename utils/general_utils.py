import csv
import datetime
import subprocess

# ───── CSV Utilities ─────

def save_to_csv(timed_waypoints, filename):
    """Write time-stamped waypoints to a CSV file."""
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
    """Load header and data from a CSV file."""
    data = []
    with open(filename, 'r', newline='') as csvfile:
        reader = csv.reader(csvfile)
        header = next(reader)
        for row in reader:
            data.append([float(value) for value in row])
    return header, data

# ───── Logging with Timestamps ─────

def print_t(*args, **kwargs):
    """Print with timestamp prefix."""
    # Get the current timestamp
    current_time = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
    
    # Use built-in print to display the timestamp followed by the message
    print(f"[{current_time}]", *args, **kwargs)

def input_t(literal):
    """Input with timestamp prefix."""
    # Get the current timestamp
    current_time = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
    
    # Use built-in print to display the timestamp followed by the message
    return input(f"[{current_time}] {literal}")

def run_command(command):
    """Run a shell command and show output/errors."""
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