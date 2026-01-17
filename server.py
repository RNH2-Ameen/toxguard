from flask import Flask, request, jsonify, render_template
from flask_socketio import SocketIO, emit
import time
import datetime
import numpy as np
from sklearn.linear_model import LinearRegression
import csv
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'
socketio = SocketIO(app, cors_allowed_origins="*")

# --- CONFIGURATION: PATH FIX ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_FILE = os.path.join(BASE_DIR, 'toxguard_dataset.csv')

# --- GLOBAL STORAGE ---
workers = {}
START_TIME = time.time()
DANGER_THRESHOLD = 2000 
FALL_GRAVITY_LIMIT = 2.0  # Threshold: If G-Force > 2.0, it's a fall

# --- HELPER: SAVE TO CSV ---
def save_to_csv(data_dict):
    """Appends data to the CSV file."""
    file_exists = os.path.isfile(DATASET_FILE)
    
    with open(DATASET_FILE, mode='a', newline='') as file:
        fieldnames = ['timestamp', 'worker_id', 'gas', 'temp', 'humidity', 'spo2', 'hr', 'ax', 'ay', 'az', 'risk_prediction']
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(data_dict)

# --- AI LOGIC (UPDATED WITH FALL DETECTION) ---
def predict_risk(worker_id):
    w = workers[worker_id]
    
    # 1. FALL DETECTION CHECK (High Priority)
    # We check if the latest 'ax' (Vertical/Forward G) is high
    latest_ax = w["latest"].get("ax", 0.0)
    
    if abs(latest_ax) > FALL_GRAVITY_LIMIT:
        return "FALL DETECTED!"

    # 2. GAS PREDICTION (Standard Logic)
    if len(w["gas"]) < 10: return "Gathering Data..."

    X = np.array(w["time"]).reshape(-1, 1)
    y = np.array(w["gas"])
    
    model = LinearRegression()
    model.fit(X, y)
    slope = model.coef_[0]
    intercept = model.intercept_

    if slope <= 0.1: return "Stable"

    time_left = (DANGER_THRESHOLD - intercept) / slope
    current = time.time() - START_TIME
    remaining = time_left - current

    if remaining < 0: return "CRITICAL!"
    elif remaining > 3600: return "> 1 Hr Safe"
    return f"{int(remaining/60)} Mins Left"

# --- ROUTES ---

@app.route('/')
def overview():
    return render_template('index.html')

@app.route('/history_dashboard')
def history_dashboard():
    return render_template('history.html')

@app.route('/worker/<worker_id>')
def worker_detail(worker_id):
    return render_template('worker.html', worker_id=worker_id)

@app.route('/api/get_fleet_summary')
def get_fleet_summary():
    worker_stats = {}
    try:
        if os.path.isfile(DATASET_FILE):
            with open(DATASET_FILE, mode='r') as file:
                reader = csv.DictReader(file)
                for row in reader:
                    wid = row['worker_id']
                    if wid not in worker_stats:
                        worker_stats[wid] = { "id": wid, "max_gas": 0, "latest_risk": "Stable", "temp_sum": 0, "count": 0, "latest_time": "" }
                    
                    stats = worker_stats[wid]
                    try:
                        gas = float(row['gas'])
                        temp = float(row['temp'])
                    except ValueError: continue

                    if gas > stats['max_gas']: stats['max_gas'] = gas
                    stats['temp_sum'] += temp
                    stats['count'] += 1
                    stats['latest_risk'] = row['risk_prediction'] 
                    stats['latest_time'] = row['timestamp']

        summary_list = []
        for wid, stats in worker_stats.items():
            avg_temp = round(stats['temp_sum'] / stats['count'], 1) if stats['count'] > 0 else 0
            
            # MANAGER LOGIC
            action = "Stable"
            if "FALL" in stats['latest_risk']:      action = "MEDICAL ASSISTANCE" # Handle Fall
            elif "CRITICAL" in stats['latest_risk']: action = "REPLACE NOW"
            elif "Mins" in stats['latest_risk']:     action = "PREPARE BACKUP"
            else:                                    action = "ON DUTY"

            summary_list.append({
                "id": wid, "max_gas": stats['max_gas'], "avg_temp": avg_temp,
                "status": stats['latest_risk'], "action": action, "last_seen": stats['latest_time']
            })
        
        summary_list.sort(key=lambda x: x['max_gas'], reverse=True)
        return jsonify(summary_list)
    except Exception as e:
        print(f"Error generating summary: {e}")
        return jsonify([])

@app.route('/history/<worker_id>')
def get_worker_history(worker_id):
    worker_data = []
    try:
        if os.path.isfile(DATASET_FILE):
            with open(DATASET_FILE, mode='r') as file:
                reader = csv.DictReader(file)
                for row in reader:
                    if row['worker_id'] == worker_id:
                        worker_data.append(row)
                worker_data = worker_data[-100:] 
        return jsonify(worker_data)
    except Exception as e:
        print(f"Error reading worker history: {e}")
        return jsonify([])

@app.route('/update_data', methods=['POST'])
def receive_data():
    try:
        data = request.json
        wid = data.get('worker_id', 'Unknown')
        
        if wid not in workers:
            workers[wid] = {"gas": [], "time": [], "latest": {}}

        current_time = time.time() - START_TIME
        w = workers[wid]
        
        # --- SMART ADAPTER ---
        hum_val = data.get('humidity', 0)
        if hum_val == 0: hum_val = data.get('hum', 0)

        ax = data.get('ax', 0.0)
        if ax == 0.0: ax = data.get('accelX', 0.0)
            
        ay = data.get('ay', 0.0)
        az = data.get('az', 0.0)

        # 1. Update Memory
        w["latest"] = {
            "gas": data.get('gas', 0),
            "hr": data.get('hr', 0),
            "spo2": data.get('spo2', 0),
            "temp": data.get('temp', 0),
            "humidity": hum_val, 
            "ax": ax, "ay": ay, "az": az 
        }
        
        w["gas"].append(data.get('gas', 0))
        w["time"].append(current_time)
        
        if len(w["gas"]) > 60:
            w["gas"].pop(0)
            w["time"].pop(0)

        # 2. Run AI (Includes Fall Check now)
        prediction = predict_risk(wid)
        w["latest"]["prediction"] = prediction

        # 3. Save to History
        csv_row = {
            'timestamp': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            'worker_id': wid,
            'gas': w["latest"]["gas"],
            'temp': w["latest"]["temp"],
            'humidity': w["latest"]["humidity"],
            'spo2': w["latest"]["spo2"],
            'hr': w["latest"]["hr"],
            'ax': ax, 'ay': ay, 'az': az, 
            'risk_prediction': prediction
        }
        save_to_csv(csv_row)

        # 4. Update Website
        # Added "FALL" to the Danger check
        is_danger = "Mins" in prediction or "CRITICAL" in prediction or "FALL" in prediction
        
        socketio.emit('update_overview', {
            "id": wid,
            "data": w["latest"],
            "status": "DANGER" if is_danger else "SAFE"
        })

        socketio.emit(f'update_{wid}', {
            "latest": w["latest"],
            "prediction": prediction
        })

        return jsonify({"status": "success"})
    except Exception as e:
        print(e)
        return jsonify({"status": "error"}), 400

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)