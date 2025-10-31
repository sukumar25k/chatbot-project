from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from groq import Groq
from gtts import gTTS
import PyPDF2
import docx
import base64
import io
import uuid
import os
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize Flask app
app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///chatbot.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
db = SQLAlchemy(app)
CORS(app)  # Enable CORS for all routes

# Database Models
class Conversation(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    messages = db.relationship('Message', backref='conversation', lazy=True, cascade='all, delete-orphan')

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.String(36), db.ForeignKey('conversation.id'))
    content = db.Column(db.Text, nullable=False)
    role = db.Column(db.String(10), nullable=False)  # 'user' or 'assistant'
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

# Initialize Groq client
try:
    groq_client = Groq(api_key=os.environ.get('GROQ_API_KEY'))
    print("✅ Groq client initialized successfully!")
except Exception as e:
    print(f"❌ Failed to initialize Groq client: {e}")
    groq_client = None

# Utility Functions
def extract_text_from_pdf(file):
    """Extract text from PDF file"""
    try:
        pdf_reader = PyPDF2.PdfReader(file)
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text() + "\n"
        return text.strip()
    except Exception as e:
        raise Exception(f"Failed to read PDF: {str(e)}")

def extract_text_from_docx(file):
    """Extract text from DOCX file"""
    try:
        doc = docx.Document(file)
        text = ""
        for paragraph in doc.paragraphs:
            text += paragraph.text + "\n"
        return text.strip()
    except Exception as e:
        raise Exception(f"Failed to read DOCX: {str(e)}")

# API Routes
@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'message': 'NeuroChat AI Server is running!',
        'timestamp': datetime.utcnow().isoformat(),
        'groq_available': groq_client is not None
    })

@app.route('/api/chat', methods=['POST'])
def chat():
    """Main chat endpoint"""
    try:
        # Get and validate request data
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No JSON data provided'}), 400
        
        user_message = data.get('message', '').strip()
        if not user_message:
            return jsonify({'error': 'Message cannot be empty'}), 400
        
        conversation_id = data.get('conversationId')
        
        print(f"💬 Chat request - Message: '{user_message[:50]}...', Conversation ID: {conversation_id}")

        # Handle conversation
        if not conversation_id:
            # Create new conversation
            conversation = Conversation(
                title=user_message[:50] + '...' if len(user_message) > 50 else user_message
            )
            db.session.add(conversation)
            db.session.flush()  # Get ID without committing
            conversation_id = conversation.id
            print(f"🆕 Created new conversation: {conversation_id}")
        else:
            # Verify existing conversation
            conversation = Conversation.query.get(conversation_id)
            if not conversation:
                return jsonify({'error': 'Conversation not found'}), 404

        # Save user message
        user_msg = Message(
            conversation_id=conversation_id,
            content=user_message,
            role='user'
        )
        db.session.add(user_msg)

        # Generate AI response using Groq
        if groq_client:
            try:
                print("🤖 Calling Groq API...")
                response = groq_client.chat.completions.create(
                    messages=[
                        {
                            "role": "system",
                            "content": "You are a helpful, friendly AI assistant. Provide clear, accurate, and concise responses. Be conversational but professional."
                        },
                        {
                            "role": "user",
                            "content": user_message
                        }
                    ],
                    model="llama-3.1-8b-instant",
                    temperature=0.7,
                    max_tokens=1024,
                    top_p=1,
                    stream=False
                )
                ai_response = response.choices[0].message.content
                print(f"✅ Groq Response generated: {ai_response[:100]}...")
            except Exception as e:
                print(f"❌ Groq API error: {e}")
                ai_response = "I apologize, but I'm experiencing technical difficulties. Please try again in a moment."
        else:
            ai_response = f"I understand you're asking about: '{user_message}'. This is a demo response since the AI service is not available."
            print("⚠️ Using demo response (Groq not available)")

        # Save AI response
        ai_msg = Message(
            conversation_id=conversation_id,
            content=ai_response,
            role='assistant'
        )
        db.session.add(ai_msg)
        
        # Commit all changes
        db.session.commit()

        return jsonify({
            'response': ai_response,
            'conversationId': conversation_id,
            'timestamp': datetime.utcnow().isoformat()
        })

    except Exception as e:
        db.session.rollback()
        print(f"💥 Chat endpoint error: {str(e)}")
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@app.route('/api/conversations', methods=['GET'])
def get_conversations():
    """Get all conversations"""
    try:
        conversations = Conversation.query.order_by(Conversation.created_at.desc()).all()
        
        result = {
            'conversations': [
                {
                    'id': conv.id,
                    'title': conv.title or 'New Conversation',
                    'created_at': conv.created_at.isoformat(),
                    'message_count': len(conv.messages),
                    'last_message': conv.messages[-1].content if conv.messages else ''
                }
                for conv in conversations
            ]
        }
        
        print(f"📚 Retrieved {len(conversations)} conversations")
        return jsonify(result)
        
    except Exception as e:
        print(f"💥 Get conversations error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/conversation/<conversation_id>', methods=['GET'])
def get_conversation(conversation_id):
    """Get specific conversation with messages"""
    try:
        conversation = Conversation.query.get(conversation_id)
        if not conversation:
            return jsonify({'error': 'Conversation not found'}), 404

        messages = [
            {
                'id': msg.id,
                'role': msg.role,
                'content': msg.content,
                'timestamp': msg.timestamp.isoformat()
            }
            for msg in conversation.messages
        ]

        return jsonify({
            'id': conversation.id,
            'title': conversation.title,
            'created_at': conversation.created_at.isoformat(),
            'messages': messages
        })

    except Exception as e:
        print(f"💥 Get conversation error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/conversation/<conversation_id>', methods=['DELETE'])
def delete_conversation(conversation_id):
    """Delete a conversation"""
    try:
        conversation = Conversation.query.get(conversation_id)
        if not conversation:
            return jsonify({'error': 'Conversation not found'}), 404

        db.session.delete(conversation)
        db.session.commit()
        
        print(f"🗑️ Deleted conversation: {conversation_id}")
        return jsonify({'message': 'Conversation deleted successfully'})

    except Exception as e:
        db.session.rollback()
        print(f"💥 Delete conversation error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/upload', methods=['POST'])
def upload_file():
    """Handle file uploads"""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        print(f"📁 Processing file upload: {file.filename}")

        # Validate file type and extract text
        filename = file.filename.lower()
        
        if filename.endswith('.pdf'):
            text = extract_text_from_pdf(file)
        elif filename.endswith('.docx'):
            text = extract_text_from_docx(file)
        elif filename.endswith('.txt'):
            text = file.read().decode('utf-8')
        else:
            return jsonify({'error': 'Unsupported file type. Please upload PDF, DOCX, or TXT files.'}), 400

        # Limit text length for response
        if len(text) > 2000:
            text = text[:2000] + "... [truncated]"

        print(f"✅ File processed successfully. Text length: {len(text)}")
        
        return jsonify({
            'filename': file.filename,
            'content': text,
            'message': 'File uploaded and processed successfully',
            'text_length': len(text)
        })

    except Exception as e:
        print(f"💥 File upload error: {e}")
        return jsonify({'error': f'File processing failed: {str(e)}'}), 500

@app.route('/api/text-to-speech', methods=['POST'])
def text_to_speech():
    """Convert text to speech"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No JSON data provided'}), 400

        text = data.get('text', '').strip()
        if not text:
            return jsonify({'error': 'Text is required'}), 400

        print(f"🔊 Generating speech for text: {text[:100]}...")

        # Generate speech
        tts = gTTS(text=text, lang='en', slow=False)
        audio_buffer = io.BytesIO()
        tts.write_to_fp(audio_buffer)
        audio_buffer.seek(0)

        # Convert to base64
        audio_base64 = base64.b64encode(audio_buffer.read()).decode('utf-8')

        return jsonify({
            'audio': audio_base64,
            'text': text,
            'format': 'audio/mp3',
            'length': len(text)
        })

    except Exception as e:
        print(f"💥 Text-to-speech error: {e}")
        return jsonify({'error': f'Speech generation failed: {str(e)}'}), 500

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Endpoint not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal server error'}), 500

# Initialize database
def init_db():
    """Initialize database tables"""
    try:
        with app.app_context():
            db.create_all()
            print("✅ Database initialized successfully")
    except Exception as e:
        print(f"❌ Database initialization failed: {e}")

if __name__ == '__main__':
    # Initialize database
    init_db()
    
    # Print startup information
    print("=" * 60)
    print("🚀 NeuroChat AI Server Starting...")
    print("📍 Server URL: http://localhost:5001")
    print("🤖 AI Provider: Groq")
    print("📚 Model: llama-3.1-8b-instant")
    print("💾 Database: SQLite")
    print("🎤 Features: Chat, File Upload, Text-to-Speech")
    print("=" * 60)
    
    # Start the server
    app.run(debug=True, host='0.0.0.0', port=5001)
