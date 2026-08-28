from flask import Flask, render_template, jsonify, request, session, redirect, url_for
import pandas as pd
import os
import sys
from pathlib import Path
from functools import wraps
from datetime import datetime
import requests
import json

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / 'models' / 'disease_risk_model.pkl'
if not MODEL_PATH.exists():
    print("="*60)
    print(f"FATAL ERROR: Model file '{MODEL_PATH}' not found.")
    print("Please run the training script first: >>> python model_trainer.py")
    print("="*60)
    sys.exit(1)

try:
    from models.prediction import get_water_quality_predictions, generate_alert_messages, generate_community_alert
except ImportError as e:
    get_water_quality_predictions = generate_alert_messages = generate_community_alert = None
    print(f"WARNING: Could not import prediction helper functions ({e}).")

try:
    from alert_sender import send_alert_notification
except ImportError as e:
    send_alert_notification = None
    print(f"WARNING: Could not import alert sender ({e}).")

app = Flask(__name__)
app.secret_key = 'your_super_secret_key_for_sih_v3' 

# --- Gemini API Configuration ---
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-05-20:generateContent"
# ** YOUR API KEY IS NOW INCLUDED **
API_KEY = "AIzaSyD1mu5OF9KSSEiFczzLwj1_XNl9thd4v-w" 
# --- User Management ---
USERS = {
    "health_officer": {"password": "govtsafe", "role": "Health Officer"},
    "asha_worker": {"password": "healthyindia", "role": "ASHA"}
}
report_history_store = []

# --- Decorator for Authentication ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- Routes ---
@app.route('/')
def root():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = USERS.get(username)
        if user and user['password'] == password:
            session['username'] = username
            session['role'] = user['role']
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html', error="Invalid username or password")
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    user_role = session.get('role', 'ASHA')
    return render_template('index.html', username=session.get('username'), role=user_role)

# --- API Endpoints ---
@app.route('/api/locations')
@login_required
def get_locations():
    df = pd.read_csv('data/water_data_for_map.csv')
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/dam_incidents')
@login_required
def get_dam_incidents():
    if session.get('role') != 'Health Officer': return jsonify({"error": "Unauthorized access"}), 403
    df = pd.read_csv('data/dam_incidents.csv')
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/history')
@login_required
def get_history():
    return jsonify(report_history_store)

@app.route('/api/predict_and_alert', methods=['POST'])
@login_required
def predict_and_alert():
    try:
        if get_water_quality_predictions is None:
            raise RuntimeError("Prediction functions are unavailable. Check model file and imports.")

        data = request.json
        required_fields = ['fecal_coliform_max', 'total_coliform_max', 'bod_max', 'do_min', 'conductivity_max']
        input_data = {field: float(data.get(field)) for field in required_fields}
        risks = get_water_quality_predictions(input_data)
        location_name = data.get('location_name', 'Unnamed Location')
        official_alerts = generate_alert_messages(location_name, risks)
        community_alerts = generate_community_alert(location_name, risks)
        recipient_phone = data.get('recipient_phone')
        alert_method = data.get('alert_method', 'sms')
        alert_sent_status = "Not Sent (No Number)"
        if recipient_phone and send_alert_notification is not None:
            success, message = send_alert_notification(recipient_phone, official_alerts['english_alert'], method=alert_method)
            alert_sent_status = message if success else f"Failed: {message}"
        elif recipient_phone:
            alert_sent_status = "Alert sender disabled. Could not send SMS."
        report = {
            "type": "Prediction Alert", "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "location_name": location_name, "risks": risks, "official_alerts": official_alerts,
            "community_alerts": community_alerts, "affected_patients": int(data.get('affected_patients', 0)),
            "alert_sent_status": alert_sent_status, "submitted_by": session.get('username')
        }
        report_history_store.insert(0, report)
        return jsonify(report)
    except Exception as e:
        return jsonify({"error": f"An internal server error occurred: {str(e)}"}), 500

@app.route('/api/submit_report', methods=['POST'])
@login_required
def submit_report():
    if session.get('role') != 'ASHA': return jsonify({"error": "Unauthorized"}), 403
    data = request.json
    report = {
        "type": "Field Report", "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "location_name": data.get('location_name', 'Unknown Location'),
        "water_color": data.get('water_color'), "water_smell": data.get('water_smell'),
        "visible_pollution": data.get('visible_pollution'),
        "affected_patients": int(data.get('affected_patients', 0)),
        "comments": data.get('comments'), "submitted_by": session.get('username')
    }
    report_history_store.insert(0, report)
    return jsonify({"message": "Report submitted successfully!", "report": report}), 201

@app.route('/api/generate_advice', methods=['POST'])
@login_required
def generate_advice():
    if session.get('role') != 'ASHA': return jsonify({"error": "Unauthorized"}), 403
    if not API_KEY:
        return jsonify({"error": "Gemini API key is not configured in the backend."}), 500
    report_data = request.json
    prompt = f"""
    You are a public health expert for rural India. An ASHA worker has submitted a field report from '{report_data.get('location_name')}'. Details: Color '{report_data.get('water_color')}', Smell '{report_data.get('water_smell')}', Pollution '{report_data.get('visible_pollution')}', Patients: {report_data.get('affected_patients')}. Generate a short, simple, actionable public health advisory in both English and Hindi. Return as a valid JSON object with keys 'english_advisory' and 'hindi_advisory'.
    """
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    try:
        response = requests.post(f"{GEMINI_API_URL}?key={API_KEY}", json=payload)
        response.raise_for_status()
        result = response.json()
        advice_text_string = result['candidates'][0]['content']['parts'][0]['text']
        advice_dict = json.loads(advice_text_string)
        return jsonify(advice_dict)
    except Exception as e:
        print(f"Gemini API error: {e}")
        return jsonify({"error": "Failed to generate AI advice."}), 500

@app.route('/api/summarize_reports', methods=['GET'])
@login_required
def summarize_reports():
    if session.get('role') != 'Health Officer': return jsonify({"error": "Unauthorized"}), 403
    if not API_KEY:
        return jsonify({"error": "Gemini API key is not configured in the backend."}), 500
    latest_reports = report_history_store[:10]
    if not latest_reports: return jsonify({"summary": "Not enough reports to generate a summary."})
    reports_text = "\n---\n".join([f"Report from {r.get('submitted_by')}: Location: {r.get('location_name')}, Patients: {r.get('affected_patients')}" for r in latest_reports])
    prompt = f"You are an analyst for a district health official in India. Summarize these reports: {reports_text}"
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    try:
        response = requests.post(f"{GEMINI_API_URL}?key={API_KEY}", json=payload)
        response.raise_for_status()
        result = response.json()
        summary = result['candidates'][0]['content']['parts'][0]['text']
        return jsonify({"summary": summary})
    except Exception as e:
        print(f"Gemini API error: {e}")
        return jsonify({"error": f"Failed to generate summary: {e}"}), 500

if __name__ == '__main__':
    app.run(debug=True)