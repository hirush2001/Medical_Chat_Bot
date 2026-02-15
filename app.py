from flask import Flask, request, jsonify
import mysql.connector
import google.generativeai as genai
import os
from dotenv import load_dotenv
from flask_cors import CORS



# ---------------------- Load Environment ---------------------- #
load_dotenv()  # Load .env variables




DB_HOST = os.getenv("DB_HOST")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME", "eldercare")
DB_PORT = int(os.getenv("DB_PORT", 3306))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# ---------------------- Flask & Gemini Setup ---------------------- #
app = Flask(__name__)
CORS(app)  # Allow cross-origin requests
genai.configure(api_key=GEMINI_API_KEY)

# ---------------------- Connect to MySQL ---------------------- #
try:
    db = mysql.connector.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        port=DB_PORT
    )
    print("✅ Connected to MySQL successfully!")
except mysql.connector.Error as err:
    print(f"❌ MySQL Connection Error: {err}")
    exit(1)

# ---------------------- Helper Functions ---------------------- #
def get_elder_full_data(elder_id):
    cursor = db.cursor(dictionary=True, buffered=True)
    query = """
    SELECT e.elder_id, e.email, e.contact_number, e.full_name,
           p.address, p.age, p.guardian_email, p.guardian_fullname, p.guardian_phone, p.guardian_relationship,
           h.bpressure, h.pulserate, h.sugarlevel, h.temparature
    FROM elders e
    LEFT JOIN elder_profile p ON e.elder_id = p.elder_id
    LEFT JOIN health h ON e.elder_id = h.elder_id
    WHERE e.elder_id = %s
    """
    cursor.execute(query, (elder_id,))
    elder_info = cursor.fetchone()
    cursor.close()

    if not elder_info:
        return None

    # Medications
    cursor = db.cursor(dictionary=True, buffered=True)
    cursor.execute(
        "SELECT medicine_name, dosage, time FROM medication_schedule WHERE elder_id=%s", 
        (elder_id,)
    )
    elder_info['medications'] = cursor.fetchall()
    cursor.close()

    # Care requests
    cursor = db.cursor(dictionary=True, buffered=True)
    cursor.execute(
        "SELECT req_date, status FROM care_request WHERE elder_id=%s", 
        (elder_id,)
    )
    elder_info['care_requests'] = cursor.fetchall()
    cursor.close()

    return elder_info

def chat_with_gemini(user_message, elder_data):
    model = genai.GenerativeModel("gemini-2.5-flash")
    meds_text = "\n".join(
        [f"{m['medicine_name']} - {m['dosage']} at {m['time']}" for m in elder_data['medications']]
    ) or "None"
    care_text = "\n".join(
        [f"{c['req_date']} - {c['status']}" for c in elder_data['care_requests']]
    ) or "None"

    context = f"""
You are a helpful and cautious medical assistant for elderly care. 
Provide short, clear advice (1-2 sentences). 
Do NOT diagnose, prescribe, or suggest medications. 
Focus on simple care steps and when to contact a doctor. 
Always be polite and easy to understand.

Elder Information:
ID: {elder_data.get('elder_id')}
Name: {elder_data.get('full_name')}
Email: {elder_data.get('email')}
Contact: {elder_data.get('contact_number')}

Profile:
Address: {elder_data.get('address')}
Age: {elder_data.get('age')}
Guardian Name: {elder_data.get('guardian_fullname')}
Guardian Email: {elder_data.get('guardian_email')}
Guardian Phone: {elder_data.get('guardian_phone')}
Guardian Relationship: {elder_data.get('guardian_relationship')}

Latest Health Record:
Blood Pressure: {elder_data.get('bpressure')}
Pulse Rate: {elder_data.get('pulserate')}
Sugar Level: {elder_data.get('sugarlevel')}
Temperature: {elder_data.get('temparature')}

Medication Schedule:
{meds_text}

Care Requests:
{care_text}

User Message: {user_message}
    """
    response = model.generate_content(context)
    return response.text

# ---------------------- Flask API Endpoint ---------------------- #
@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json()
    elder_id = data.get("elder_id")
    user_message = data.get("message")

    if not elder_id or not user_message:
        return jsonify({"error": "elder_id and message required"}), 400

    elder_data = get_elder_full_data(elder_id)
    if not elder_data:
        return jsonify({"error": "No data found for this elder_id"}), 404

    reply = chat_with_gemini(user_message, elder_data)
    return jsonify({"reply": reply})

# ---------------------- Run Flask ---------------------- #
if __name__ == "__main__":
    app.run(debug=True)

