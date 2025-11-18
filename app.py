from flask import Flask, render_template, request, redirect, url_for, send_file, jsonify
import os
import sqlite3
import numpy as np
import cv2
import tensorflow as tf
from groq import Groq
from tensorflow.keras.preprocessing import image
from reportlab.pdfgen import canvas
from datetime import datetime
import random
import string
import time
from werkzeug.utils import secure_filename
from gtts import gTTS
from dotenv import load_dotenv
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.sql import func

load_dotenv()

app = Flask(__name__)
app.secret_key = "temp_secret_key"
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['ALLOWED_EXTENSIONS'] = {'webm', 'wav', 'mp3', 'm4a'}

# --- Database setup for chatbot ---
Base = declarative_base()

# Define ChatResponse model for storing chatbot responses
class ChatResponse(Base):
    __tablename__ = 'chat_responses'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=True)  # Can be null for guest users
    query_text = Column(Text, nullable=False)
    response_text = Column(Text, nullable=False)
    audio_filename = Column(String(255))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

# Database configuration
SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL', 'sqlite:///chatbot.db')
engine = create_engine(SQLALCHEMY_DATABASE_URI, future=True)
SessionLocal = scoped_session(sessionmaker(bind=engine))
Base.metadata.create_all(bind=engine)

# --- Groq Setup ---
try:
    # Get API key from environment variable
    api_key = os.environ.get("GROQ_API_KEY")
    
    if api_key and api_key.startswith("gsk_"):
        groq_client = Groq(api_key=api_key)
        print("✅ Groq client initialized successfully!")
        print(f"🔑 Using API key: {api_key[:10]}...{api_key[-4:]}")
    else:
        print("❌ ERROR: Invalid or missing GROQ_API_KEY in .env file")
        print("💡 Make sure your .env file contains: GROQ_API_KEY=your_actual_key")
        groq_client = None
        
except Exception as e:
    print(f"❌ Error initializing Groq client: {e}")
    groq_client = None

# --- Database initialization for main app ---
def init_db():
    conn = sqlite3.connect('database/agri.db')
    conn.execute('''CREATE TABLE IF NOT EXISTS records(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        crop TEXT, disease TEXT, confidence REAL,
        temperature REAL, humidity REAL, rainfall REAL, ph REAL,
        yield_pred REAL, date TEXT)''')
    conn.close()

init_db()

# --- Load Models (with fallback) ---
try:
    disease_model = tf.keras.models.load_model('models/disease_model.h5')
except:
    disease_model = None

try:
    yield_model = tf.keras.models.load_model('models/yield_model.h5')
except:
    yield_model = None

# --- Utility functions for chatbot ---
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def transcribe_audio_groq(filepath):
    try:
        with open(filepath, "rb") as f:
            response = groq_client.audio.transcriptions.create(
                model="whisper-large-v3-turbo",
                file=f,
            )
        return response.text
    except Exception as e:
        print(f"⚠️ Transcription error: {e}")
        return None

def get_answer_groq(question):
    try:
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system", 
                    "content": """You are AgriAssist, a helpful AI assistant for Indian farmers. 
                    Provide practical, actionable advice about:
                    - Crop cultivation and management
                    - Pest and disease control
                    - Soil health and fertilization
                    - Weather impact on farming
                    - Irrigation techniques
                    - Government schemes for farmers
                    - Market prices and trends
                    
                    Keep responses clear, concise, and focused on practical solutions.
                    Use simple language that farmers can understand.
                    Provide specific recommendations when possible."""
                },
                {
                    "role": "user", 
                    "content": question
                }
            ],
            temperature=0.7,
            max_tokens=1024
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"⚠️ Chat API error: {e}")
        return "Sorry, the chatbot could not connect to the Groq server right now."

def text_to_audio(text, filename):
    try:
        tts = gTTS(text)
        audio_path = os.path.join("static/audio", f"{filename}.mp3")
        os.makedirs(os.path.dirname(audio_path), exist_ok=True)
        tts.save(audio_path)
        return audio_path
    except Exception as e:
        print(f"⚠️ Text-to-speech error: {e}")
        return None

def store_chat_response(user_id, query_text, response_text, audio_filename=None):
    """Store chat response in database"""
    try:
        db = SessionLocal()
        chat_response = ChatResponse(
            user_id=user_id,
            query_text=query_text,
            response_text=response_text,
            audio_filename=audio_filename
        )
        db.add(chat_response)
        db.commit()
        db.close()
        return True
    except Exception as e:
        print(f"⚠️ Database storage error: {e}")
        return False

def get_chat_history(user_id=None, limit=50):
    """Retrieve chat history from database"""
    try:
        db = SessionLocal()
        if user_id:
            history = db.query(ChatResponse).filter(
                ChatResponse.user_id == user_id
            ).order_by(ChatResponse.created_at.desc()).limit(limit).all()
        else:
            history = db.query(ChatResponse).order_by(
                ChatResponse.created_at.desc()
            ).limit(limit).all()
        db.close()
        return history
    except Exception as e:
        print(f"⚠️ Database retrieval error: {e}")
        return []

# --- Homepage ---
@app.route('/')
def home():
    return render_template('index.html')

# --- Chatbot ---
@app.route('/chatbot')
def chatbot():
    return render_template('chatbot.html')

# --- Chatbot API Endpoint ---
@app.route('/api/chat', methods=['POST'])
def chat_api():
    try:
        data = request.get_json()
        user_message = data.get('message', '')
        
        if not user_message.strip():
            return jsonify({'error': 'Empty message'}), 400
        
        # Check if Groq client is available
        if groq_client is None:
            bot_response = f"I received your message: '{user_message}'. This is a demo response. In production, this would connect to an AI agricultural assistant."
            return jsonify({'response': bot_response})
        
        # Use Groq AI for agricultural assistance
        answer = get_answer_groq(user_message)
        
        return jsonify({'response': answer})
    
    except Exception as e:
        print(f"Error in chat_api: {e}")
        return jsonify({'error': str(e)}), 500

# --- Disease Detection ---
@app.route('/detect', methods=['POST'])
def detect():
    if 'leaf' not in request.files:
        return "No file uploaded!"
    file = request.files['leaf']
    path = os.path.join('static', file.filename)
    file.save(path)

    # Preprocess image
    img = image.load_img(path, target_size=(224, 224))
    img_array = image.img_to_array(img) / 255.0
    img_array = np.expand_dims(img_array, axis=0)

    if disease_model:
        prediction = disease_model.predict(img_array)
        disease_class = np.argmax(prediction)
        confidence = np.max(prediction) * 100
    else:
        disease_class = np.random.choice(['Blight', 'Rust', 'Healthy'])
        confidence = np.random.uniform(80, 95)

    return render_template('disease_result.html',
                           image_path=path,
                           disease=disease_class,
                           confidence=round(confidence, 2))

# --- Yield Prediction ---
@app.route('/predict', methods=['POST'])
def predict():
    try:
        temperature = float(request.form['temperature'])
        humidity = float(request.form['humidity'])
        rainfall = float(request.form['rainfall'])
        ph = float(request.form['ph'])
        
        # Validate input ranges
        if not (0 <= temperature <= 50):
            return render_template('error.html', message="Temperature must be between 0°C and 50°C")
        if not (0 <= humidity <= 100):
            return render_template('error.html', message="Humidity must be between 0% and 100%")
        if not (0 <= rainfall <= 1000):
            return render_template('error.html', message="Rainfall must be between 0mm and 1000mm")
        if not (3 <= ph <= 10):
            return render_template('error.html', message="pH must be between 3 and 10")
        
        input_data = np.array([[temperature, humidity, rainfall, ph]])
        
        if yield_model:
            yield_pred = yield_model.predict(input_data, verbose=0)[0][0]
        else:
            # Fallback calculation for demo
            base_yield = 1000  # kg/hectare base
            temp_factor = max(0, 1 - abs(temperature - 25) * 0.02)  # Optimal ~25°C
            humidity_factor = max(0, 1 - abs(humidity - 70) * 0.01)  # Optimal ~70%
            rain_factor = max(0, 1 - abs(rainfall - 500) * 0.001)  # Optimal ~500mm
            ph_factor = max(0, 1 - abs(ph - 6.5) * 0.1)  # Optimal ~6.5
            
            yield_pred = base_yield * temp_factor * humidity_factor * rain_factor * ph_factor
        
        # Get crop recommendations
        crop_recommendations = recommend_crops(temperature, humidity, rainfall, ph)
        
        # Save to database
        conn = sqlite3.connect('database/agri.db')
        conn.execute('''INSERT INTO records 
                       (temperature, humidity, rainfall, ph, yield_pred, date) 
                       VALUES (?, ?, ?, ?, ?, ?)''',
                    (temperature, humidity, rainfall, ph, yield_pred, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        conn.close()
        
        return render_template('yield_prediction.html',
                           yield_pred=round(yield_pred, 2),
                           temperature=temperature,
                           humidity=humidity,
                           rainfall=rainfall,
                           ph=ph,
                           crop_recommendations=crop_recommendations)
    
    except ValueError:
        return render_template('error.html', message="Invalid input values! Please enter numeric values.")
    except Exception as e:
        return render_template('error.html', message=f"Error in prediction: {str(e)}")

# --- Crop Recommendation Function ---
def recommend_crops(temperature, humidity, rainfall, ph):
    """
    Recommend suitable crops based on environmental conditions
    """
    crops = {
        'Rice': {'temp_range': (20, 35), 'humidity_range': (60, 90), 'rainfall_range': (150, 300), 'ph_range': (5.0, 7.5)},
        'Wheat': {'temp_range': (10, 25), 'humidity_range': (40, 70), 'rainfall_range': (50, 100), 'ph_range': (6.0, 7.5)},
        'Maize': {'temp_range': (18, 32), 'humidity_range': (50, 80), 'rainfall_range': (60, 120), 'ph_range': (5.8, 7.5)},
        'Cotton': {'temp_range': (20, 35), 'humidity_range': (40, 70), 'rainfall_range': (50, 100), 'ph_range': (5.5, 8.5)},
        'Sugarcane': {'temp_range': (20, 35), 'humidity_range': (60, 85), 'rainfall_range': (150, 250), 'ph_range': (6.0, 7.5)},
        'Soybean': {'temp_range': (20, 30), 'humidity_range': (50, 80), 'rainfall_range': (60, 120), 'ph_range': (6.0, 7.0)},
        'Potato': {'temp_range': (15, 25), 'humidity_range': (60, 85), 'rainfall_range': (50, 150), 'ph_range': (5.0, 6.5)},
        'Tomato': {'temp_range': (18, 27), 'humidity_range': (60, 85), 'rainfall_range': (60, 150), 'ph_range': (5.5, 7.0)},
        'Barley': {'temp_range': (12, 25), 'humidity_range': (40, 70), 'rainfall_range': (40, 100), 'ph_range': (6.0, 7.5)},
        'Groundnut': {'temp_range': (20, 30), 'humidity_range': (50, 80), 'rainfall_range': (50, 125), 'ph_range': (5.5, 7.0)},
        'Chickpea': {'temp_range': (15, 25), 'humidity_range': (40, 70), 'rainfall_range': (40, 80), 'ph_range': (6.0, 7.5)},
        'Paddy': {'temp_range': (22, 32), 'humidity_range': (70, 90), 'rainfall_range': (150, 300), 'ph_range': (5.0, 6.5)},
        'Millet': {'temp_range': (20, 35), 'humidity_range': (30, 70), 'rainfall_range': (25, 60), 'ph_range': (6.0, 7.5)},
        'Sunflower': {'temp_range': (18, 30), 'humidity_range': (40, 70), 'rainfall_range': (50, 100), 'ph_range': (6.0, 7.5)},
        'Rapeseed': {'temp_range': (10, 25), 'humidity_range': (50, 80), 'rainfall_range': (40, 100), 'ph_range': (5.5, 7.5)}
    }
    
    suitable_crops = []
    highly_suitable = []
    moderately_suitable = []
    
    for crop, conditions in crops.items():
        temp_min, temp_max = conditions['temp_range']
        humidity_min, humidity_max = conditions['humidity_range']
        rainfall_min, rainfall_max = conditions['rainfall_range']
        ph_min, ph_max = conditions['ph_range']
        
        # Calculate suitability score
        score = 0
        
        # Temperature suitability
        if temp_min <= temperature <= temp_max:
            score += 3
        elif temp_min - 5 <= temperature <= temp_max + 5:
            score += 1
            
        # Humidity suitability
        if humidity_min <= humidity <= humidity_max:
            score += 3
        elif humidity_min - 10 <= humidity <= humidity_max + 10:
            score += 1
            
        # Rainfall suitability
        if rainfall_min <= rainfall <= rainfall_max:
            score += 3
        elif rainfall_min - 50 <= rainfall <= rainfall_max + 50:
            score += 1
            
        # pH suitability
        if ph_min <= ph <= ph_max:
            score += 3
        elif ph_min - 0.5 <= ph <= ph_max + 0.5:
            score += 1
        
        if score >= 10:
            highly_suitable.append(crop)
        elif score >= 7:
            moderately_suitable.append(crop)
        elif score >= 5:
            suitable_crops.append(crop)
    
    return {
        'highly_suitable': highly_suitable[:3],  # Top 3 highly suitable
        'moderately_suitable': moderately_suitable[:3],  # Top 3 moderately suitable
        'suitable': suitable_crops[:3]  # Top 3 suitable
    }

# --- Dashboard ---
@app.route('/dashboard')
def dashboard():
    conn = sqlite3.connect('database/agri.db')
    data = conn.execute("SELECT * FROM records").fetchall()
    conn.close()
    return render_template('dashboard.html', data=data)

# --- Generate PDF Report ---
@app.route('/download_report')
def download_report():
    filename = "static/report_" + datetime.now().strftime("%Y%m%d%H%M%S") + ".pdf"
    c = canvas.Canvas(filename)
    c.drawString(100, 800, "AgriGuard Report")
    c.drawString(100, 780, "Generated on: " + str(datetime.now()))
    c.drawString(100, 760, "Crop Disease and Yield Report Summary")
    c.save()
    return send_file(filename, as_attachment=True)

# --- Chat History Page ---
@app.route('/chat-history')
def chat_history():
    """Chat history page"""
    return render_template("history.html")

# --- Unified Chat Endpoint ---
@app.route("/chat", methods=["POST"])
def chat_endpoint():
    """Handle chat requests from the frontend"""
    try:
        user_id = None
        
        # Check if Groq client is available
        if not groq_client:
            return jsonify({
                'text': '⚠️ Chat service is currently unavailable. Please check if Groq API key is properly configured.',
                'voice': None
            }), 503
        
        # Check if it's an audio file
        if 'audio' in request.files:
            audio = request.files['audio']
            if audio and allowed_file(audio.filename):
                filename = secure_filename(audio.filename)
                filepath = os.path.join("uploads", filename)
                os.makedirs("uploads", exist_ok=True)
                audio.save(filepath)
                
                # Transcribe audio
                transcription = transcribe_audio_groq(filepath)
                if not transcription:
                    return jsonify({'error': 'Failed to transcribe audio'}), 400
                
                # Get AI response
                answer = get_answer_groq(transcription)
                
                # Generate voice response
                voice_filename = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
                text_to_audio(answer, voice_filename)
                
                # Store in database
                store_chat_response(user_id, transcription, answer, f"{voice_filename}.mp3")
                
                return jsonify({
                    'text': f"🎤 Transcribed: {transcription}\n\n🤖 Answer: {answer}",
                    'voice': url_for('static', filename='audio/' + voice_filename + '.mp3')
                })
        
        # Check if it's text input (form data)
        elif 'text' in request.form:
            question = request.form['text']
            if not question.strip():
                return jsonify({'error': 'Empty message'}), 400
                
            answer = get_answer_groq(question)
            voice_filename = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
            text_to_audio(answer, voice_filename)
            
            # Store in database
            store_chat_response(user_id, question, answer, f"{voice_filename}.mp3")
            
            return jsonify({
                'text': answer,
                'voice': url_for('static', filename='audio/' + voice_filename + '.mp3')
            })
        
        # Check if it's JSON data
        elif request.is_json:
            data = request.get_json()
            question = data.get('message', '')
            if not question.strip():
                return jsonify({'error': 'Empty message'}), 400
                
            answer = get_answer_groq(question)
            voice_filename = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
            text_to_audio(answer, voice_filename)
            
            # Store in database
            store_chat_response(user_id, question, answer, f"{voice_filename}.mp3")
            
            return jsonify({
                'text': answer,
                'voice': url_for('static', filename='audio/' + voice_filename + '.mp3')
            })
        
        return jsonify({'error': 'No valid input found'}), 400
        
    except Exception as e:
        print(f"Error in chat endpoint: {e}")
        return jsonify({'error': str(e)}), 500

@app.route("/api/history", methods=["GET"])
def api_chat_history():
    """API endpoint to get chat history"""
    user_id = None  # In a real app, this would come from session
    limit = request.args.get('limit', 50, type=int)
    history = get_chat_history(user_id, limit)
    
    history_data = []
    for item in history:
        history_data.append({
            'id': item.id,
            'query_text': item.query_text,
            'response_text': item.response_text,
            'audio_filename': item.audio_filename,
            'created_at': item.created_at.isoformat() if item.created_at else None
        })
    
    return jsonify({'history': history_data})

@app.route("/api/clear-history", methods=["POST"])
def api_clear_history():
    """API endpoint to clear chat history"""
    try:
        db = SessionLocal()
        user_id = None  # In a real app, this would come from session
        if user_id:
            db.query(ChatResponse).filter(ChatResponse.user_id == user_id).delete()
        else:
            db.query(ChatResponse).delete()
        db.commit()
        db.close()
        return jsonify({'status': 'success', 'message': 'Chat history cleared'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# --- Main execution block ---
if __name__ == "__main__":
    os.makedirs("uploads", exist_ok=True)
    os.makedirs("static/audio", exist_ok=True)
    
    # Run Flask app
    app.run(debug=True, port=5000)