import csv
import os
import random
from datetime import datetime, timedelta

# FILE CONFIGURATION
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_FILE = os.path.join(BASE_DIR, 'toxguard_dataset.csv')

# WORKER PROFILES
workers = ["Worker_01", "Worker_02", "Worker_03", "Worker_04"]

# GENERATE 100 LINES OF DATA
data_rows = []
start_time = datetime.now() - timedelta(minutes=30)

print(f"Generating data in: {DATASET_FILE}")

for i in range(100):
    timestamp = (start_time + timedelta(seconds=i*5)).strftime("%Y-%m-%d %H:%M:%S")
    
    for worker in workers:
        # Simulate different scenarios
        if worker == "Worker_01": # DANGER
            gas = 1500 + (i * 10)
            status = "CRITICAL!" if gas > 2000 else "Stable"
            ax, ay, az = 0.5, 0.2, 0.1 # Fallen
        elif worker == "Worker_02": # STABLE
            gas = random.randint(100, 200)
            status = "Stable"
            ax, ay, az = 0.0, 0.0, 9.8 # Standing
        else:
            gas = random.randint(50, 150)
            status = "Stable"
            ax, ay, az = 0.1, 0.1, 9.7

        row = {
            'timestamp': timestamp,
            'worker_id': worker,
            'gas': gas,
            'temp': round(random.uniform(26.0, 30.0), 1),
            'humidity': round(random.uniform(50.0, 60.0), 1),
            'spo2': random.randint(95, 99),
            'hr': random.randint(70, 110),
            'ax': ax, 'ay': ay, 'az': az,
            'risk_prediction': status
        }
        data_rows.append(row)

# WRITE TO CSV
with open(DATASET_FILE, mode='w', newline='') as file:
    fieldnames = ['timestamp', 'worker_id', 'gas', 'temp', 'humidity', 'spo2', 'hr', 'ax', 'ay', 'az', 'risk_prediction']
    writer = csv.DictWriter(file, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(data_rows)

print("SUCCESS! Dummy data has been created.")
print("Restart your server.py now.")