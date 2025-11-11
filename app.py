from flask import Flask, render_template, request, redirect, session, url_for, flash, jsonify
from flask_socketio import SocketIO, emit, join_room, leave_room
import sqlite3
import hashlib
import re
import os
from functools import wraps
from dotenv import load_dotenv
from pathlib import Path
from datetime import datetime

# Load environment variables from .env file
env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path)

# Flask app setup
app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")
app.secret_key = 'mindmendor_secret_key_2024'
import logging
# Ensure logger prints debug/info from socket handlers
app.logger.setLevel(logging.DEBUG)

# Store online users and typing status
online_users = set()
typing_users = {}
# Map of user_id -> set of socket session ids (for targeted emits)
user_socket_sids = {}

# Check if HuggingFace token is configured
if not os.getenv('HF_API_TOKEN'):
    print("Warning: HF_API_TOKEN not found in environment variables")
    print(f"Looking for .env file in: {env_path}")

# === PASSWORD HASHING ===
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def validate_email(email):
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

# === DATABASE INITIALIZATION ===
def init_db():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Users table with profile fields
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    role TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Add display_name and bio columns if they don't exist
    try:
        c.execute('ALTER TABLE users ADD COLUMN display_name TEXT')
    except sqlite3.OperationalError:
        pass  # Column already exists
        
    try:
        c.execute('ALTER TABLE users ADD COLUMN bio TEXT')
    except sqlite3.OperationalError:
        pass  # Column already exists
    
    # User Settings table
    c.execute('''CREATE TABLE IF NOT EXISTS user_settings (
                    user_id INTEGER PRIMARY KEY,
                    email_notifications BOOLEAN DEFAULT 1,
                    session_reminders BOOLEAN DEFAULT 1,
                    profile_visibility BOOLEAN DEFAULT 1,
                    activity_tracking BOOLEAN DEFAULT 0,
                    theme TEXT DEFAULT 'light',
                    FOREIGN KEY (user_id) REFERENCES users(id))''')
    
    # Therapists table
    c.execute('''CREATE TABLE IF NOT EXISTS therapists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    title TEXT NOT NULL,
                    specialization TEXT NOT NULL,
                    experience INTEGER NOT NULL,
                    availability TEXT NOT NULL)''')
    
    # Sessions table
    c.execute('''CREATE TABLE IF NOT EXISTS therapy_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    therapist_id INTEGER NOT NULL,
                    session_date TEXT NOT NULL,
                    session_time TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id),
                    FOREIGN KEY (therapist_id) REFERENCES therapists(id))''')
    
    # SOS Alerts table
    c.execute('''CREATE TABLE IF NOT EXISTS sos_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    location TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    resolved_at TIMESTAMP,
                    resolved_by INTEGER,
                    notes TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id),
                    FOREIGN KEY (resolved_by) REFERENCES users(id))''')
    
    # Mood Tracking table
    c.execute('''CREATE TABLE IF NOT EXISTS mood_tracking (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    mood TEXT NOT NULL,
                    note TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id))''')
    
    # Public Chat Messages table
    c.execute('''CREATE TABLE IF NOT EXISTS public_chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id))''')

    # Private chat rooms for sessions and messages
    c.execute('''CREATE TABLE IF NOT EXISTS private_chat_rooms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    admin_id INTEGER NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (session_id) REFERENCES therapy_sessions(id),
                    FOREIGN KEY (user_id) REFERENCES users(id),
                    FOREIGN KEY (admin_id) REFERENCES users(id))''')

    c.execute('''CREATE TABLE IF NOT EXISTS private_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    room_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (room_id) REFERENCES private_chat_rooms(id),
                    FOREIGN KEY (user_id) REFERENCES users(id))''')

    # Emergency chat rooms (for SOS) and messages
    c.execute('''CREATE TABLE IF NOT EXISTS emergency_rooms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sos_alert_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    admin_id INTEGER NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (sos_alert_id) REFERENCES sos_alerts(id),
                    FOREIGN KEY (user_id) REFERENCES users(id),
                    FOREIGN KEY (admin_id) REFERENCES users(id))''')

    c.execute('''CREATE TABLE IF NOT EXISTS emergency_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    room_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (room_id) REFERENCES emergency_rooms(id),
                    FOREIGN KEY (user_id) REFERENCES users(id))''')
    
    # Personal direct messages (user-to-user or user-to-admin)
    c.execute('''CREATE TABLE IF NOT EXISTS personal_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender_id INTEGER NOT NULL,
                    recipient_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    read_status BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (sender_id) REFERENCES users(id),
                    FOREIGN KEY (recipient_id) REFERENCES users(id))''')
    
    # Create admin user if not exists
    admin_email = "admin@mindmendor.com"
    admin_password = hash_password("admin123")
    try:
        c.execute('INSERT OR IGNORE INTO users (email, password, role) VALUES (?, ?, ?)',
                 (admin_email, admin_password, 'admin'))
    except:
        pass
    
    # Add sample therapists if none exist
    c.execute('SELECT COUNT(*) FROM therapists')
    if c.fetchone()[0] == 0:
        sample_therapists = [
            ('Dr. Sarah Johnson', 'Clinical Psychologist', 'Anxiety and Depression', 10, 'Available'),
            ('Dr. Michael Chen', 'Cognitive Behavioral Therapist', 'Stress Management', 8, 'Available'),
            ('Dr. Emily Martinez', 'Licensed Counselor', 'Trauma and PTSD', 12, 'Available'),
            ('Dr. James Wilson', 'Family Therapist', 'Relationships and Family Issues', 15, 'Available')
        ]
        c.executemany('INSERT INTO therapists (name, title, specialization, experience, availability) VALUES (?, ?, ?, ?, ?)',
                     sample_therapists)
    
    conn.commit()
    conn.close()

init_db()

# --- Hugging Face integration (chat endpoint) ---
try:
    from hf_infer import get_response
except Exception:
    # If hf_infer is missing or fails to import, provide a fallback function
    def get_response(message: str, conversation_id: str = None) -> str:
        return "Hugging Face helper not available. Please ensure hf_infer.py exists and requests/python-dotenv are installed."

# === DECORATORS ===
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'email' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'email' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            flash('Admin access required', 'error')
            return redirect(url_for('blogs'))
        return f(*args, **kwargs)
    return decorated_function

# === ROUTES ===

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'email' in session:
        return redirect(url_for('admin_dashboard') if session.get('role') == 'admin' else url_for('blogs'))
    
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        if not email or not password:
            flash('Please fill in all fields', 'error')
            return render_template('login.html')
        
        hashed_password = hash_password(password)
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE email=? AND password=?', (email, hashed_password))
        user = c.fetchone()
        conn.close()

        if user:
            session['user_id'] = user[0]
            session['email'] = user[1]
            session['role'] = user[3]
            flash(f'Welcome back, {user[1]}!', 'success')
            if user[3] == 'admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('blogs'))
        else:
            flash('Invalid email or password', 'error')
    
    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        role = request.form.get('role', 'user')

        if not email or not password:
            flash('Please fill in all fields', 'error')
            return render_template('signup.html')
        
        if not validate_email(email):
            flash('Please enter a valid email address', 'error')
            return render_template('signup.html')
        
        if len(password) < 6:
            flash('Password must be at least 6 characters long', 'error')
            return render_template('signup.html')

        hashed_password = hash_password(password)

        try:
            conn = sqlite3.connect('users.db')
            c = conn.cursor()
            c.execute('INSERT INTO users (email, password, role) VALUES (?, ?, ?)',
                      (email, hashed_password, role))
            conn.commit()
            conn.close()
            flash('Account created successfully! Please login.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('User with this email already exists!', 'error')
        except Exception as e:
            flash('An error occurred during registration', 'error')
    
    return render_template('signup.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out successfully', 'info')
    return redirect(url_for('login'))

# === USER ROUTES ===
@app.route('/blogs')
@login_required
def blogs():
    return render_template('blogs.html', email=session.get('email'), role=session.get('role'))

@app.route('/update_profile', methods=['POST'])
@login_required
def update_profile():
    try:
        display_name = request.form.get('displayName', '').strip()
        bio = request.form.get('bio', '').strip()
        
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        
        # Add columns if they don't exist
        c.execute('PRAGMA table_info(users)')
        columns = [column[1] for column in c.fetchall()]
        
        if 'display_name' not in columns:
            c.execute('ALTER TABLE users ADD COLUMN display_name TEXT')
        if 'bio' not in columns:
            c.execute('ALTER TABLE users ADD COLUMN bio TEXT')
        
        # Update user profile
        c.execute('''UPDATE users 
                     SET display_name = ?, bio = ?
                     WHERE id = ?''',
                 (display_name, bio, session['user_id']))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Profile updated successfully'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/save_settings', methods=['POST'])
@login_required
def save_settings():
    try:
        data = request.get_json()
        
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        
        # Add settings table if it doesn't exist
        c.execute('''CREATE TABLE IF NOT EXISTS user_settings
                     (user_id INTEGER PRIMARY KEY,
                      email_notifications BOOLEAN,
                      session_reminders BOOLEAN,
                      profile_visibility BOOLEAN,
                      activity_tracking BOOLEAN,
                      theme TEXT,
                      FOREIGN KEY (user_id) REFERENCES users(id))''')
        
        # Update or insert settings
        c.execute('''INSERT OR REPLACE INTO user_settings 
                     (user_id, email_notifications, session_reminders, 
                      profile_visibility, activity_tracking, theme)
                     VALUES (?, ?, ?, ?, ?, ?)''',
                 (session['user_id'],
                  data.get('emailNotifications', True),
                  data.get('sessionReminders', True),
                  data.get('profileVisibility', True),
                  data.get('activityTracking', False),
                  data.get('theme', 'light')))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Settings saved successfully'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/track_mood', methods=['POST'])
@login_required
def track_mood():
    try:
        data = request.get_json()
        mood = data.get('mood')
        note = data.get('note', '')
        
        if not mood:
            return jsonify({'success': False, 'message': 'Mood is required'}), 400
            
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('INSERT INTO mood_tracking (user_id, mood, note) VALUES (?, ?, ?)',
                 (session['user_id'], mood, note))
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Mood tracked successfully'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/get_mood_history')
@login_required
def get_mood_history():
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('''SELECT mood, note, created_at 
                    FROM mood_tracking 
                    WHERE user_id = ? 
                    ORDER BY created_at DESC 
                    LIMIT 30''', (session['user_id'],))
        moods = [{'mood': row[0], 'note': row[1], 'date': row[2]} for row in c.fetchall()]
        conn.close()
        
        return jsonify({'success': True, 'moods': moods})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/my-profile')
@login_required
def my_profile():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # First ensure the columns exist
    try:
        c.execute('ALTER TABLE users ADD COLUMN display_name TEXT')
    except sqlite3.OperationalError:
        pass  # Column already exists
        
    try:
        c.execute('ALTER TABLE users ADD COLUMN bio TEXT')
    except sqlite3.OperationalError:
        pass  # Column already exists
    
    # Now fetch the user data
    c.execute('SELECT email, role, display_name, bio FROM users WHERE id = ?', (session['user_id'],))
    user_data = c.fetchone()
    conn.close()
    
    return render_template('profile.html',
                         email=user_data[0],
                         role=user_data[1],
                         display_name=user_data[2] if user_data[2] else '',
                         bio=user_data[3] if user_data[3] else '')

@app.route('/settings')
@login_required
def settings():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Create settings table if it doesn't exist
    c.execute('''CREATE TABLE IF NOT EXISTS user_settings
                 (user_id INTEGER PRIMARY KEY,
                  email_notifications BOOLEAN,
                  session_reminders BOOLEAN,
                  profile_visibility BOOLEAN,
                  activity_tracking BOOLEAN,
                  theme TEXT,
                  FOREIGN KEY (user_id) REFERENCES users(id))''')
    
    # Get user settings
    c.execute('''SELECT email_notifications, session_reminders, 
                        profile_visibility, activity_tracking, theme
                 FROM user_settings 
                 WHERE user_id = ?''', (session['user_id'],))
    settings = c.fetchone()
    
    if not settings:
        # Insert default settings if none exist
        c.execute('''INSERT INTO user_settings 
                     (user_id, email_notifications, session_reminders, 
                      profile_visibility, activity_tracking, theme)
                     VALUES (?, ?, ?, ?, ?, ?)''',
                 (session['user_id'], True, True, True, False, 'light'))
        conn.commit()
        settings = (True, True, True, False, 'light')
    
    conn.close()
    
    return render_template('settings.html',
                         email=session.get('email'),
                         role=session.get('role'),
                         settings={
                             'emailNotifications': settings[0],
                             'sessionReminders': settings[1],
                             'profileVisibility': settings[2],
                             'activityTracking': settings[3],
                             'theme': settings[4]
                         })

@app.route('/healthProblems')
@login_required
def health_problems():
    return render_template('healthProblems.html', email=session.get('email'), role=session.get('role'))

@app.route('/sessions')
@login_required
def sessions_page():
    from datetime import datetime
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Get all therapists
    c.execute('SELECT * FROM therapists')
    therapists = c.fetchall()
    
    # Get user's upcoming sessions
    c.execute('''SELECT s.*, t.name, t.title 
                 FROM therapy_sessions s 
                 JOIN therapists t ON s.therapist_id = t.id 
                 WHERE s.user_id = ? AND s.status = 'scheduled'
                 ORDER BY s.session_date, s.session_time''', 
             (session['user_id'],))
    upcoming_sessions = c.fetchall()
    
    conn.close()

    # Get today's date for the date input's min attribute
    today = datetime.now().strftime('%Y-%m-%d')
    
    return render_template('session.html',
                         email=session['email'],
                         role=session.get('role'),
                         therapists=therapists,
                         upcoming_sessions=upcoming_sessions,
                         today=today)

@app.route('/sessions/book', methods=['POST'])
@login_required
def book_session():
    from datetime import datetime, timedelta
    
    therapist_id = request.form.get('therapist_id')
    if not therapist_id:
        flash('Invalid request', 'error')
        return redirect(url_for('sessions_page'))
    
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        
        # Check if therapist exists and is available
        c.execute('SELECT name, availability FROM therapists WHERE id = ?', (therapist_id,))
        therapist = c.fetchone()
        if not therapist:
            flash('Therapist not found', 'error')
            return redirect(url_for('sessions_page'))
        if therapist[1] != 'Available':
            flash('This therapist is not available at the moment', 'error')
            return redirect(url_for('sessions_page'))
        
        # Check if user already has an active session
        c.execute('''SELECT COUNT(*) FROM therapy_sessions 
                     WHERE user_id = ? AND status = 'scheduled' ''', 
                 (session['user_id'],))
        if c.fetchone()[0] > 0:
            flash('You already have an active session. Please complete or cancel it before booking a new one.', 'error')
            return redirect(url_for('sessions_page'))
        
        # Set session for next available slot
        next_slot = get_next_available_slot(c, therapist_id)
        if not next_slot:
            flash('No available slots found for this therapist. Please try another therapist.', 'error')
            return redirect(url_for('sessions_page'))
        
        session_date, session_time = next_slot
        
        # Book the session
        c.execute('''INSERT INTO therapy_sessions 
                     (user_id, therapist_id, session_date, session_time, status, created_at) 
                     VALUES (?, ?, ?, ?, 'scheduled', CURRENT_TIMESTAMP)''',
                 (session['user_id'], therapist_id, session_date, session_time))
        conn.commit()
        # Create a private chat room for this session between the user and an admin
        try:
            session_id = c.lastrowid
            c.execute("SELECT id FROM users WHERE role='admin' LIMIT 1")
            admin_row = c.fetchone()
            if admin_row:
                admin_id = admin_row[0]
                # Ensure no duplicate room
                c.execute('SELECT id FROM private_chat_rooms WHERE session_id = ?', (session_id,))
                if not c.fetchone():
                    c.execute('INSERT INTO private_chat_rooms (session_id, user_id, admin_id) VALUES (?, ?, ?)',
                              (session_id, session['user_id'], admin_id))
                    conn.commit()
        except Exception:
            # Do not block booking if chat room creation fails
            conn.rollback()
        
        # Format time for display
        formatted_time = datetime.strptime(session_time, '%H:%M').strftime('%I:%M %p')
        formatted_date = datetime.strptime(session_date, '%Y-%m-%d').strftime('%B %d, %Y')
        
        flash(f'Session booked successfully with {therapist[0]} for {formatted_date} at {formatted_time}!', 'success')
        
    except Exception as e:
        flash('Error booking session. Please try again.', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('sessions_page'))

def get_next_available_slot(cursor, therapist_id):
    """Helper function to find the next available slot for a therapist."""
    from datetime import datetime, timedelta
    
    # Get all booked slots for this therapist
    cursor.execute('''SELECT session_date, session_time 
                     FROM therapy_sessions 
                     WHERE therapist_id = ? 
                     AND status = 'scheduled'
                     ORDER BY session_date, session_time''', 
                  (therapist_id,))
    booked_slots = set((date, time) for date, time in cursor.fetchall())
    
    # Start looking from tomorrow
    current_date = datetime.now().date() + timedelta(days=1)
    end_date = current_date + timedelta(days=30)  # Look up to 30 days ahead
    
    # Available time slots (9 AM to 4 PM, hourly slots)
    time_slots = ['09:00', '10:00', '11:00', '13:00', '14:00', '15:00', '16:00']
    
    # Find the next available slot
    while current_date <= end_date:
        date_str = current_date.strftime('%Y-%m-%d')
        for time_slot in time_slots:
            if (date_str, time_slot) not in booked_slots:
                return date_str, time_slot
        current_date += timedelta(days=1)
    
    return None

@app.route('/sessions/cancel/<int:session_id>')
@login_required
def cancel_session(session_id):
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        
        # Verify session belongs to user
        c.execute('SELECT user_id FROM therapy_sessions WHERE id = ?', (session_id,))
        session_info = c.fetchone()
        
        if not session_info or session_info[0] != session['user_id']:
            flash('Invalid session or unauthorized', 'error')
            return redirect(url_for('sessions_page'))
        
        # Cancel the session
        c.execute('UPDATE therapy_sessions SET status = "cancelled" WHERE id = ?', (session_id,))
        conn.commit()
        flash('Session cancelled successfully', 'success')
        
    except Exception as e:
        flash('Error cancelling session', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('sessions_page'))


# Chat page (Hugging Face backed)
@app.route('/chat')
@login_required  # Protect chat behind login
def chat_page():
    return render_template('chat.html')

@app.route('/chat', methods=['POST'])
@login_required  # Protect API behind login
def chat_api():
    data = request.get_json() or {}
    message = data.get('message', '').strip()
    if not message:
        return jsonify({'error': 'empty message'}), 400

    # Use user ID as conversation ID to maintain history
    user_id = str(session.get('user_id', ''))
    reply = get_response(message, conversation_id=user_id)
    return jsonify({'reply': reply})

@app.route('/public-chat')
@login_required
def public_chat():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Get recent messages with user info
    c.execute('''
        SELECT m.*, u.email, u.display_name 
        FROM public_chat_messages m
        JOIN users u ON m.user_id = u.id
        ORDER BY m.created_at DESC 
        LIMIT 100
    ''')
    messages = [
        {
            'id': row[0],
            'user_id': row[1],
            'message': row[2],
            'created_at': row[3],
            'email': row[4],
            'display_name': row[5]
        }
        for row in c.fetchall()
    ]
    messages.reverse()  # Show oldest first
    
    conn.close()
    return render_template('public-chat.html', messages=messages)

@socketio.on('connect')
def handle_connect(auth=None):
    if 'user_id' not in session:
        return False
    
    # Add user to online users
    online_users.add(session['user_id'])
    # register socket sid for this user for direct emits
    try:
        sid = request.sid
        user_socket_sids.setdefault(session['user_id'], set()).add(sid)
        print(f"Socket connected: user_id={session['user_id']} sid={sid}")
    except Exception:
        pass
    
    # Get user info
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('SELECT email, display_name FROM users WHERE id = ?', (session['user_id'],))
    user_info = c.fetchone()
    conn.close()
    
        # Broadcast updated online users list
    emit_online_users()

@socketio.on('disconnect')
def handle_disconnect():
    if 'user_id' in session:
        # remove sid mapping
        try:
            sid = request.sid
            sids = user_socket_sids.get(session['user_id'])
            if sids and sid in sids:
                sids.discard(sid)
                if not sids:
                    user_socket_sids.pop(session['user_id'], None)
            print(f"Socket disconnected: user_id={session['user_id']} sid={sid}")
        except Exception:
            pass
        online_users.discard(session['user_id'])
        emit_online_users()

@socketio.on('message')
def handle_message(data):
    if 'user_id' not in session:
        return
    
    message = data.get('message', '').strip()
    if not message:
        return
    
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    try:
        # Save message to database
        c.execute('''INSERT INTO public_chat_messages (user_id, message, created_at)
                    VALUES (?, ?, CURRENT_TIMESTAMP)''',
                 (session['user_id'], message))
        conn.commit()
        
        # Get user info
        c.execute('SELECT email, display_name FROM users WHERE id = ?', (session['user_id'],))
        user_info = c.fetchone()
        
        # Broadcast message to all users
        payload = {
            'type': 'message',
            'user_id': session['user_id'],
            'email': user_info[0],
            'display_name': user_info[1],
            'message': message,
            'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        socketio.emit('message', payload)
        
    finally:
        conn.close()

@socketio.on('typing')
def handle_typing(data):
    """Handle typing indicator events"""
    if 'user_id' not in session:
        return

    typing = data.get('typing', False)
    user_id = session['user_id']

    # Update typing status
    if typing:
        typing_users[user_id] = datetime.now()
    else:
        typing_users.pop(user_id, None)
    
    # Get user info
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('SELECT email, display_name FROM users WHERE id = ?', (user_id,))
    user_info = c.fetchone()
    conn.close()
    
    # Broadcast typing status
    payload = {
        'type': 'typing',
        'user_id': user_id,
        'email': user_info[0],
        'display_name': user_info[1],
        'typing': typing
    }
    socketio.emit('typing', payload)

@socketio.on('refresh_users')
def handle_refresh_users():
    """Handle request to refresh online users list"""
    if 'user_id' in session:
        emit_online_users()


# ==== Private chat handlers and routes ====
@app.route('/private-chat-by-session/<int:session_id>')
@login_required
def private_chat_by_session(session_id):
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        c.execute('SELECT id FROM private_chat_rooms WHERE session_id = ?', (session_id,))
        row = c.fetchone()
        if not row:
            flash('No private chat for this session', 'error')
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('private_chat', room_id=row[0]))
    finally:
        conn.close()


@app.route('/private-chat/<int:room_id>')
@login_required
def private_chat(room_id):
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        c.execute('SELECT session_id, user_id, admin_id FROM private_chat_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        if not room:
            flash('Private chat not found', 'error')
            return redirect(url_for('blogs'))

        session_id, user_id, admin_id = room
        current = session.get('user_id')
        # only allow participants
        if current not in (user_id, admin_id) and session.get('role') != 'admin':
            flash('Unauthorized to access this private chat', 'error')
            return redirect(url_for('blogs'))

        # load messages
        c.execute('''SELECT pm.id, pm.user_id, pm.message, pm.created_at, u.display_name 
                     FROM private_messages pm 
                     JOIN users u ON pm.user_id = u.id 
                     WHERE pm.room_id = ?
                     ORDER BY pm.created_at ASC''', (room_id,))
        messages = [
            {'id': r[0], 'user_id': r[1], 'message': r[2], 'created_at': r[3], 'display_name': r[4]}
            for r in c.fetchall()
        ]

        return render_template('private-chat.html', room_id=room_id, messages=messages, email=session.get('email'))
    finally:
        conn.close()


@socketio.on('join_private')
def handle_join_private(data):
    room_id = data.get('room_id')
    if not room_id or 'user_id' not in session:
        return
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        c.execute('SELECT user_id, admin_id FROM private_chat_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        if not room:
            return
        user_id, admin_id = room
        if session['user_id'] not in (user_id, admin_id) and session.get('role') != 'admin':
            return
        room_name = f'private_{room_id}'
        join_room(room_name)
        emit('joined_private', {'room_id': room_id, 'user_id': session['user_id']}, room=room_name)
    finally:
        conn.close()


@socketio.on('join_emergency')
def handle_join_emergency(data):
    room_id = data.get('room_id')
    sos_id = data.get('sos_id')
    # If room_id not provided, allow joining by sos_id (create/find emergency_room)
    if not room_id:
        if not sos_id or 'user_id' not in session:
            return
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        try:
            # ensure sos alert exists
            c.execute('SELECT id, user_id FROM sos_alerts WHERE id = ?', (sos_id,))
            alert = c.fetchone()
            if not alert:
                return
            # find or create emergency_room for this sos
            c.execute('SELECT id, user_id, admin_id FROM emergency_rooms WHERE sos_alert_id = ?', (sos_id,))
            room = c.fetchone()
            if not room:
                # assign first admin or current user if admin
                c.execute("SELECT id FROM users WHERE role='admin' LIMIT 1")
                admin_row = c.fetchone()
                admin_id = admin_row[0] if admin_row else (session.get('user_id') if session.get('role') == 'admin' else None)
                c.execute('INSERT INTO emergency_rooms (sos_alert_id, user_id, admin_id) VALUES (?, ?, ?)', (sos_id, alert[1], admin_id))
                conn.commit()
                room_id = c.lastrowid
            else:
                room_id = room[0]
        finally:
            conn.close()

    if not room_id or 'user_id' not in session:
        return

    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        c.execute('SELECT user_id, admin_id, sos_alert_id FROM emergency_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        if not room:
            return
        user_id, admin_id, linked_sos = room
        if session['user_id'] not in (user_id, admin_id) and session.get('role') != 'admin':
            return
        room_name = f'emergency_{room_id}'
        join_room(room_name)
        # emit to room and directly to joining socket with sos_id and room_id
        try:
            emit('joined_emergency', {'room_id': room_id, 'sos_id': linked_sos, 'user_id': session['user_id']}, room=room_name)
            emit('joined_emergency', {'room_id': room_id, 'sos_id': linked_sos, 'user_id': session['user_id']}, to=request.sid)
            try:
                print(f"User {session['user_id']} joined emergency room {room_id} (sos={linked_sos}) with sid={request.sid}")
            except Exception:
                pass
        except Exception:
            pass
    finally:
        conn.close()


@socketio.on('emergency_message')
def handle_emergency_message(data):
    room_id = data.get('room_id')
    sos_id = data.get('sos_id')
    message = data.get('message', '').strip()
    if not room_id and sos_id:
        # map sos_id to emergency_room id
        conn_tmp = sqlite3.connect('users.db')
        c_tmp = conn_tmp.cursor()
        try:
            c_tmp.execute('SELECT id FROM emergency_rooms WHERE sos_alert_id = ?', (sos_id,))
            r = c_tmp.fetchone()
            if r:
                room_id = r[0]
        finally:
            conn_tmp.close()

    if not room_id or not message or 'user_id' not in session:
        return

    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        # Verify membership
        c.execute('SELECT user_id, admin_id FROM emergency_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        if not room:
            return
        user_id, admin_id = room
        if session['user_id'] not in (user_id, admin_id) and session.get('role') != 'admin':
            return

        # Save message
        c.execute('INSERT INTO emergency_messages (room_id, user_id, message, created_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)',
                  (room_id, session['user_id'], message))
        conn.commit()

        # Get sender info
        c.execute('SELECT display_name, email FROM users WHERE id = ?', (session['user_id'],))
        u = c.fetchone()
        display_name = u[0] if u and u[0] else (u[1] if u else 'Unknown')

        payload = {
            'type': 'emergency_message',
            'room_id': room_id,
            'user_id': session['user_id'],
            'display_name': display_name,
            'message': message,
            'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        room_name = f'emergency_{room_id}'
        # Emit to room for any joined clients
        emit('emergency_message', payload, room=room_name)

        # Also attempt targeted emits to connected sockets of the other participant(s)
        try:
            other_participants = [user_id, admin_id]
            sender = session['user_id']
            for pid in other_participants:
                if pid and pid != sender:
                    sid_set = user_socket_sids.get(pid, set())
                    try:
                        print(f"Forwarding emergency_message for room {room_id} to user {pid} sids={sid_set}")
                    except Exception:
                        pass
                    for sid in list(sid_set):
                        try:
                            socketio.emit('emergency_message', payload, to=sid)
                        except Exception:
                            pass
        except Exception:
            pass
    finally:
        conn.close()


@socketio.on('webrtc-offer')
def handle_webrtc_offer(data):
    room_id = data.get('room_id')
    sos_id = data.get('sos_id')
    sdp = data.get('sdp')
    if not room_id and sos_id:
        conn_tmp = sqlite3.connect('users.db')
        c_tmp = conn_tmp.cursor()
        try:
            c_tmp.execute('SELECT id FROM emergency_rooms WHERE sos_alert_id = ?', (sos_id,))
            r = c_tmp.fetchone()
            if r:
                room_id = r[0]
        finally:
            conn_tmp.close()
    if not room_id:
        return
    # Try to forward the offer directly to the other participant's connected socket(s)
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('SELECT user_id, admin_id FROM emergency_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        conn.close()
        if not room:
            return
        user_id, admin_id = room
        sender = session.get('user_id')
        targets = [uid for uid in (user_id, admin_id) if uid and uid != sender]
        for tid in targets:
            sid_set = user_socket_sids.get(tid, set())
            for sid in list(sid_set):
                try:
                    socketio.emit('webrtc-offer', {'sdp': sdp, 'from': sender, 'room_id': room_id}, to=sid)
                except Exception:
                    pass
    except Exception:
        # Fallback: broadcast to room (exclude sender)
        room_name = f'emergency_{room_id}'
        emit('webrtc-offer', {'sdp': sdp}, room=room_name, include_self=False)


@socketio.on('webrtc-answer')
def handle_webrtc_answer(data):
    room_id = data.get('room_id')
    sos_id = data.get('sos_id')
    sdp = data.get('sdp')
    if not room_id and sos_id:
        conn_tmp = sqlite3.connect('users.db')
        c_tmp = conn_tmp.cursor()
        try:
            c_tmp.execute('SELECT id FROM emergency_rooms WHERE sos_alert_id = ?', (sos_id,))
            r = c_tmp.fetchone()
            if r:
                room_id = r[0]
        finally:
            conn_tmp.close()
    if not room_id:
        return
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('SELECT user_id, admin_id FROM emergency_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        conn.close()
        if not room:
            return
        user_id, admin_id = room
        sender = session.get('user_id')
        targets = [uid for uid in (user_id, admin_id) if uid and uid != sender]
        for tid in targets:
            sid_set = user_socket_sids.get(tid, set())
            for sid in list(sid_set):
                try:
                    socketio.emit('webrtc-answer', {'sdp': sdp, 'from': sender, 'room_id': room_id}, to=sid)
                except Exception:
                    pass
    except Exception:
        room_name = f'emergency_{room_id}'
        emit('webrtc-answer', {'sdp': sdp}, room=room_name, include_self=False)


@socketio.on('webrtc-ice-candidate')
def handle_webrtc_ice(data):
    room_id = data.get('room_id')
    sos_id = data.get('sos_id')
    candidate = data.get('candidate')
    if not room_id and sos_id:
        conn_tmp = sqlite3.connect('users.db')
        c_tmp = conn_tmp.cursor()
        try:
            c_tmp.execute('SELECT id FROM emergency_rooms WHERE sos_alert_id = ?', (sos_id,))
            r = c_tmp.fetchone()
            if r:
                room_id = r[0]
        finally:
            conn_tmp.close()
    if not room_id or not candidate:
        return
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('SELECT user_id, admin_id FROM emergency_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        conn.close()
        if not room:
            return
        user_id, admin_id = room
        sender = session.get('user_id')
        targets = [uid for uid in (user_id, admin_id) if uid and uid != sender]
        for tid in targets:
            sid_set = user_socket_sids.get(tid, set())
            for sid in list(sid_set):
                try:
                    socketio.emit('webrtc-ice-candidate', {'candidate': candidate, 'from': sender, 'room_id': room_id}, to=sid)
                except Exception:
                    pass
    except Exception:
        room_name = f'emergency_{room_id}'
        emit('webrtc-ice-candidate', {'candidate': candidate}, room=room_name, include_self=False)


# --- WebRTC forwarding for private session chat (user <-> admin) ---
@socketio.on('webrtc-offer-private')
def handle_webrtc_offer_private(data):
    room_id = data.get('room_id')
    sdp = data.get('sdp')
    if not room_id or not sdp:
        return
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('SELECT user_id, admin_id FROM private_chat_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        conn.close()
        if not room:
            return
        user_id, admin_id = room
        sender = session.get('user_id')
        targets = [uid for uid in (user_id, admin_id) if uid and uid != sender]
        for tid in targets:
            sid_set = user_socket_sids.get(tid, set())
            for sid in list(sid_set):
                try:
                    socketio.emit('webrtc-offer-private', {'sdp': sdp, 'from': sender, 'room_id': room_id}, to=sid)
                except Exception:
                    pass
    except Exception:
        pass


@socketio.on('webrtc-answer-private')
def handle_webrtc_answer_private(data):
    room_id = data.get('room_id')
    sdp = data.get('sdp')
    if not room_id or not sdp:
        return
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('SELECT user_id, admin_id FROM private_chat_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        conn.close()
        if not room:
            return
        user_id, admin_id = room
        sender = session.get('user_id')
        targets = [uid for uid in (user_id, admin_id) if uid and uid != sender]
        for tid in targets:
            sid_set = user_socket_sids.get(tid, set())
            for sid in list(sid_set):
                try:
                    socketio.emit('webrtc-answer-private', {'sdp': sdp, 'from': sender, 'room_id': room_id}, to=sid)
                except Exception:
                    pass
    except Exception:
        pass


@socketio.on('webrtc-ice-candidate-private')
def handle_webrtc_ice_private(data):
    room_id = data.get('room_id')
    candidate = data.get('candidate')
    if not room_id or not candidate:
        return
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('SELECT user_id, admin_id FROM private_chat_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        conn.close()
        if not room:
            return
        user_id, admin_id = room
        sender = session.get('user_id')
        targets = [uid for uid in (user_id, admin_id) if uid and uid != sender]
        for tid in targets:
            sid_set = user_socket_sids.get(tid, set())
            for sid in list(sid_set):
                try:
                    socketio.emit('webrtc-ice-candidate-private', {'candidate': candidate, 'from': sender, 'room_id': room_id}, to=sid)
                except Exception:
                    pass
    except Exception:
        pass


@socketio.on('private_message')
def handle_private_message(data):
    room_id = data.get('room_id')
    message = data.get('message', '').strip()
    if not room_id or not message or 'user_id' not in session:
        return

    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        # Verify membership
        c.execute('SELECT user_id, admin_id FROM private_chat_rooms WHERE id = ?', (room_id,))
        room = c.fetchone()
        if not room:
            return
        user_id, admin_id = room
        if session['user_id'] not in (user_id, admin_id) and session.get('role') != 'admin':
            return

        # Save message
        c.execute('INSERT INTO private_messages (room_id, user_id, message, created_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)',
                  (room_id, session['user_id'], message))
        conn.commit()

        # Get sender info
        c.execute('SELECT display_name, email FROM users WHERE id = ?', (session['user_id'],))
        u = c.fetchone()
        display_name = u[0] if u and u[0] else (u[1] if u else 'Unknown')

        payload = {
            'type': 'private_message',
            'room_id': room_id,
            'user_id': session['user_id'],
            'display_name': display_name,
            'message': message,
            'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        room_name = f'private_{room_id}'
        emit('private_message', payload, room=room_name)
    finally:
        conn.close()

@socketio.on('send_personal_message')
def handle_personal_message(data):
    """Handle personal message sending via Socket.IO"""
    user_id = session.get('user_id')
    app.logger.debug('handle_personal_message called, session_user_id=%s, data=%s', user_id, data)
    if not user_id:
        app.logger.warning('Unauthenticated socket tried to send personal message')
        return
    
    recipient_id = data.get('recipient_id')
    message = data.get('message', '').strip()
    
    if not message or not recipient_id:
        return
    
    # Save to database
    conn = sqlite3.connect('users.db')
    c = conn.cursor()

    try:
        app.logger.debug('Inserting personal message: from=%s to=%s msg=%s', user_id, recipient_id, message)
        c.execute('''
            INSERT INTO personal_messages (sender_id, recipient_id, message, read_status)
            VALUES (?, ?, ?, 0)
        ''', (user_id, recipient_id, message))

        conn.commit()
        last_id = c.lastrowid
        app.logger.info('Inserted personal_messages id=%s', last_id)

        # Get current timestamp for client display
        timestamp = datetime.now().strftime('%H:%M:%S')

        # Emit to sender (confirmation)
        try:
            emit('personal_message_sent', {
                'sender_id': user_id,
                'recipient_id': recipient_id,
                'message': message,
                'created_at': timestamp
            })
            app.logger.debug('Emitted personal_message_sent to sender %s', user_id)
        except Exception as e:
            app.logger.exception('Failed to emit personal_message_sent: %s', e)

        # Emit to recipient (if they're connected)
        try:
            sid_set = user_socket_sids.get(recipient_id, set())
            if sid_set:
                for sid in list(sid_set):
                    try:
                        socketio.emit('personal_message_received', {
                            'sender_id': user_id,
                            'recipient_id': recipient_id,
                            'message': message,
                            'created_at': timestamp
                        }, to=sid)
                        app.logger.debug('Forwarded personal_message_received to recipient %s sid=%s', recipient_id, sid)
                    except Exception as e:
                        app.logger.exception('Failed to emit personal_message_received to sid %s: %s', sid, e)
            else:
                app.logger.debug('Recipient %s not connected (no sids)', recipient_id)
        except Exception:
            app.logger.exception('Error while attempting to forward personal message')
    except Exception:
        app.logger.exception('Error saving personal message')
    finally:
        conn.close()

def emit_online_users():
    """Helper function to emit the list of online users"""
    if not online_users:
        return
    
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Get info for all online users
    placeholders = ','.join('?' * len(online_users))
    c.execute(f'SELECT id, email, display_name FROM users WHERE id IN ({placeholders})', 
             list(online_users))
    users = [{
        'id': row[0],
        'email': row[1],
        'display_name': row[2]
    } for row in c.fetchall()]
    
    conn.close()
    
    socketio.emit('online_users', {
        'type': 'online_users',
        'users': users
    })


# === OAuth login handlers (routes) ===
def _create_or_login_oauth_user(email, display_name=None):
    """Helper to find or create a user given an OAuth email and set session."""


@app.route('/aboutUs')
def about_us():
    return render_template('aboutUs.html')

@app.route('/managingAnxiety')
@login_required
def managing_anxiety():
    return render_template('managingAnxiety.html', email=session['email'], role=session.get('role'))

@app.route('/understandingDepression')
@login_required
def understanding_depression():
    return render_template('understandingDepression.html', email=session['email'], role=session.get('role'))

@app.route('/stressRelief')
@login_required
def stress_relief():
    return render_template('stressRelief.html', email=session['email'], role=session.get('role'))

# === ADMIN ROUTES ===
@app.route('/admin/create_session', methods=['POST'])
@admin_required
def create_session():
    try:
        therapist_id = request.form.get('therapist_id')
        session_date = request.form.get('session_date')
        session_time = request.form.get('session_time')
        status = request.form.get('status', 'scheduled')

        if not all([therapist_id, session_date, session_time]):
            return jsonify({'success': False, 'message': 'All fields are required'}), 400

        conn = sqlite3.connect('users.db')
        c = conn.cursor()

        # Get therapist info
        c.execute('SELECT name FROM therapists WHERE id = ?', (therapist_id,))
        therapist_name = c.fetchone()
        if not therapist_name:
            conn.close()
            return jsonify({'success': False, 'message': 'Therapist not found'}), 404
        
        # Check if therapist is available
        c.execute('SELECT availability FROM therapists WHERE id = ?', (therapist_id,))
        availability = c.fetchone()
        if not availability or availability[0] != 'Available':
            conn.close()
            return jsonify({'success': False, 'message': 'Selected therapist is not available'}), 400

        # Check if the time slot is available
        c.execute('''SELECT COUNT(*) FROM therapy_sessions 
                    WHERE therapist_id = ? AND session_date = ? AND session_time = ? AND status = 'scheduled' ''',
                 (therapist_id, session_date, session_time))
        if c.fetchone()[0] > 0:
            conn.close()
            return jsonify({'success': False, 'message': 'This time slot is already booked'}), 400

        # Find a user without an active session (excluding admins)
        c.execute('''
            SELECT u.id, u.email
            FROM users u
            LEFT JOIN therapy_sessions ts ON u.id = ts.user_id AND ts.status = 'scheduled'
            WHERE u.role != 'admin' AND ts.id IS NULL
            ORDER BY RANDOM()
            LIMIT 1
        ''')
        user_result = c.fetchone()
        
        if not user_result:
            conn.close()
            return jsonify({'success': False, 'message': 'No available users found for session assignment'}), 400
            
        user_id, user_email = user_result

        # Create the session
        c.execute('''INSERT INTO therapy_sessions 
                    (user_id, therapist_id, session_date, session_time, status) 
                    VALUES (?, ?, ?, ?, ?)''',
                 (user_id, therapist_id, session_date, session_time, status))
        
        conn.commit()
        # Create a private chat room for this session between the assigned user and the admin who created it
        try:
            session_id = c.lastrowid
            admin_id = session.get('user_id')
            # Ensure no duplicate room
            c.execute('SELECT id FROM private_chat_rooms WHERE session_id = ?', (session_id,))
            if not c.fetchone():
                c.execute('INSERT INTO private_chat_rooms (session_id, user_id, admin_id) VALUES (?, ?, ?)',
                          (session_id, user_id, admin_id))
                conn.commit()
        except Exception:
            conn.rollback()
        
        # Format a nice success message
        formatted_time = datetime.strptime(session_time, '%H:%M').strftime('%I:%M %p')
        formatted_date = datetime.strptime(session_date, '%Y-%m-%d').strftime('%B %d, %Y')
        success_msg = f'Session created successfully:\n\nTherapist: {therapist_name[0]}\nUser: {user_email}\nDate: {formatted_date}\nTime: {formatted_time}'
        return jsonify({'success': True, 'message': success_msg})

    except Exception as e:
        return jsonify({'success': False, 'message': f'Error creating session: {str(e)}'}), 500
    finally:
        if 'conn' in locals():
            conn.close()

@app.route('/admin/get_session/<int:session_id>')
@admin_required
def get_session(session_id):
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        c.execute('''SELECT * FROM therapy_sessions WHERE id = ?''', (session_id,))
        session = c.fetchone()
        if session:
            return jsonify({
                'id': session[0],
                'user_id': session[1],
                'therapist_id': session[2],
                'session_date': session[3],
                'session_time': session[4],
                'status': session[5]
            })
        return jsonify({'error': 'Session not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


@app.route('/emergency-chat/<int:alert_id>')
@login_required
def emergency_chat(alert_id):
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        c.execute('SELECT id, user_id, status, location, created_at FROM sos_alerts WHERE id = ?', (alert_id,))
        alert = c.fetchone()
        if not alert:
            flash('SOS alert not found', 'error')
            return redirect(url_for('admin_dashboard'))

        # Ensure emergency_room exists
        c.execute('SELECT id, user_id, admin_id FROM emergency_rooms WHERE sos_alert_id = ?', (alert_id,))
        room = c.fetchone()
        if not room:
            # create room and assign first admin
            c.execute("SELECT id FROM users WHERE role='admin' LIMIT 1")
            admin_row = c.fetchone()
            if admin_row:
                admin_id = admin_row[0]
            else:
                admin_id = session.get('user_id') if session.get('role') == 'admin' else None
            c.execute('INSERT INTO emergency_rooms (sos_alert_id, user_id, admin_id) VALUES (?, ?, ?)',
                      (alert_id, alert[1], admin_id))
            conn.commit()
            room_id = c.lastrowid
        else:
            room_id = room[0]

        # load messages
        c.execute('''SELECT em.id, em.user_id, em.message, em.created_at, u.display_name, u.email
                     FROM emergency_messages em
                     JOIN users u ON em.user_id = u.id
                     WHERE em.room_id = ?
                     ORDER BY em.created_at ASC''', (room_id,))
        messages = [{'id': r[0], 'user_id': r[1], 'message': r[2], 'created_at': r[3], 'display_name': r[4], 'email': r[5]} for r in c.fetchall()]

        return render_template('emergency-chat.html', room_id=room_id, alert_id=alert_id, messages=messages)
    finally:
        conn.close()

@app.route('/admin/delete_session/<int:session_id>', methods=['POST'])
@admin_required
def delete_session(session_id):
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        c.execute('DELETE FROM therapy_sessions WHERE id = ?', (session_id,))
        conn.commit()
        return jsonify({'success': True, 'message': 'Session deleted successfully'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/trigger_sos', methods=['POST'])
def trigger_sos():
    if 'user_id' not in session:
        return jsonify({'status': 'error', 'message': 'Not logged in'}), 401
    
    user_id = session['user_id']
    location = request.json.get('location', '')
    
    db = sqlite3.connect('users.db')
    c = db.cursor()
    try:
        c.execute('INSERT INTO sos_alerts (user_id, status, location) VALUES (?, ?, ?)',
                 (user_id, 'active', location))
        db.commit()
        # Create or ensure an emergency room for this alert and notify admins
        sos_id = c.lastrowid
        c.execute("SELECT id FROM emergency_rooms WHERE sos_alert_id = ?", (sos_id,))
        er = c.fetchone()
        if not er:
            c.execute("SELECT id FROM users WHERE role='admin' LIMIT 1")
            admin_row = c.fetchone()
            if admin_row:
                admin_id = admin_row[0]
                c.execute('INSERT INTO emergency_rooms (sos_alert_id, user_id, admin_id) VALUES (?, ?, ?)',
                          (sos_id, user_id, admin_id))
                db.commit()
                room_id = c.lastrowid
            else:
                room_id = None
        else:
            room_id = er[0]

        # Emit a Socket.IO event so admins can be notified in real-time
        try:
            payload = {
                'sos_id': sos_id,
                'user_id': user_id,
                'location': location,
                'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'room_id': room_id
            }
            # Prefer targeted emits to connected admin sockets, fallback to broadcast
            try:
                if admin_row:
                    admin_sid_set = user_socket_sids.get(admin_row[0], set())
                    if admin_sid_set:
                        for sid in list(admin_sid_set):
                            socketio.emit('sos_alert', payload, to=sid)
                    else:
                        socketio.emit('sos_alert', payload, broadcast=True)
                else:
                    socketio.emit('sos_alert', payload, broadcast=True)
            except Exception:
                socketio.emit('sos_alert', payload, broadcast=True)
        except Exception:
            pass
        return jsonify({'status': 'success', 'message': 'SOS alert triggered'})
    except Exception as e:
        db.rollback()
        return jsonify({'status': 'error', 'message': str(e)}), 500
    finally:
        db.close()

@app.route('/resolve_sos/<int:alert_id>', methods=['POST'])
@admin_required
def resolve_sos(alert_id):
    admin_id = session['user_id']
    notes = request.json.get('notes', '')
    
    db = sqlite3.connect('users.db')
    c = db.cursor()
    try:
        c.execute('''UPDATE sos_alerts 
                    SET status = 'resolved', 
                        resolved_at = CURRENT_TIMESTAMP,
                        resolved_by = ?,
                        notes = ?
                    WHERE id = ?''', (admin_id, notes, alert_id))
        db.commit()
        # Optionally notify clients that SOS resolved
        try:
            socketio.emit('sos_resolved', {'sos_id': alert_id, 'resolved_by': admin_id}, broadcast=True)
        except Exception:
            pass
        return jsonify({'status': 'success', 'message': 'SOS alert resolved'})
    except Exception as e:
        db.rollback()
        return jsonify({'status': 'error', 'message': str(e)}), 500
    finally:
        db.close()


@app.route('/admin/resolve_sos_bulk', methods=['POST'])
@admin_required
def resolve_sos_bulk():
    """Resolve multiple sos alerts at once. Expects JSON: { ids: [1,2,3], notes: 'optional' }"""
    data = request.get_json() or {}
    ids = data.get('ids') or []
    notes = data.get('notes', '')

    if not ids or not isinstance(ids, list):
        return jsonify({'status': 'error', 'message': 'No alert ids provided'}), 400

    db = sqlite3.connect('users.db')
    c = db.cursor()
    resolved = []
    try:
        for aid in ids:
            try:
                c.execute('SELECT id FROM sos_alerts WHERE id = ?', (aid,))
                if not c.fetchone():
                    continue
                c.execute('''UPDATE sos_alerts
                             SET status = 'resolved', resolved_at = CURRENT_TIMESTAMP, resolved_by = ?, notes = ?
                             WHERE id = ?''', (session['user_id'], notes, aid))
                resolved.append(aid)
            except Exception:
                db.rollback()
        db.commit()

        # Notify clients about each resolved alert
        for aid in resolved:
            try:
                socketio.emit('sos_resolved', {'sos_id': aid, 'resolved_by': session.get('user_id')}, broadcast=True)
            except Exception:
                pass

        return jsonify({'status': 'success', 'resolved': resolved, 'message': f'Resolved {len(resolved)} alerts'})
    except Exception as e:
        db.rollback()
        return jsonify({'status': 'error', 'message': str(e)}), 500
    finally:
        db.close()

@app.route('/admin')
@admin_required
def admin_dashboard():
    from datetime import datetime, timedelta
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Get users
    c.execute('SELECT id, email, role, created_at FROM users ORDER BY created_at DESC')
    users = c.fetchall()
    
    # Get active SOS alerts
    c.execute('''SELECT s.id, s.created_at, s.location, u.email 
                 FROM sos_alerts s 
                 JOIN users u ON s.user_id = u.id 
                 WHERE s.status = 'active' 
                 ORDER BY s.created_at DESC''')
    sos_alerts = c.fetchall()
    
    # Get therapists
    c.execute('SELECT * FROM therapists')
    therapists = c.fetchall()

    # Get all therapy sessions with user and therapist info
    c.execute('''SELECT s.*, u.email as user_email, t.name as therapist_name 
                 FROM therapy_sessions s
                 JOIN users u ON s.user_id = u.id
                 JOIN therapists t ON s.therapist_id = t.id
                 ORDER BY s.session_date DESC, s.session_time DESC''')
    therapy_sessions = c.fetchall()
    
    # Get today's mood statistics
    today = datetime.now().strftime('%Y-%m-%d')
    c.execute('''SELECT mood, COUNT(*) as count 
                 FROM mood_tracking 
                 WHERE date(created_at) = ? 
                 GROUP BY mood''', (today,))
    mood_counts = dict(c.fetchall())
    
    mood_stats = {
        'excited': mood_counts.get('excited', 0),
        'happy': mood_counts.get('happy', 0),
        'neutral': mood_counts.get('neutral', 0),
        'sad': mood_counts.get('sad', 0),
        'stressed': mood_counts.get('stressed', 0)
    }
    
    # Get mood history for the past 30 days
    mood_values = {'excited': 5, 'happy': 4, 'neutral': 3, 'sad': 2, 'stressed': 1}
    dates = []
    scores = []
    
    for i in range(30, -1, -1):
        date = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
        dates.append(date)
        
        c.execute('''SELECT mood 
                     FROM mood_tracking 
                     WHERE date(created_at) = ?''', (date,))
        day_moods = c.fetchall()
        
        if day_moods:
            # Calculate average mood score for the day
            total_score = sum(mood_values[mood[0]] for mood in day_moods)
            avg_score = total_score / len(day_moods)
            scores.append(round(avg_score, 2))
        else:
            scores.append(None)  # No moods recorded for this day
    
    conn.close()

    today_date = datetime.now().strftime('%Y-%m-%d')
    
    return render_template('admin-dashboard.html', 
                         email=session['email'], 
                         users=users, 
                         user_count=len(users),
                         sos_alerts=sos_alerts,
                         therapists=therapists,
                         therapy_sessions=therapy_sessions,
                         today_date=today_date,
                         mood_stats=mood_stats,
                         mood_history_dates=dates,
                         mood_history_scores=scores)


@app.route('/admin/api/sos_list')
@admin_required
def admin_api_sos_list():
    """Return JSON list of active SOS alerts with their emergency room id (if any)."""
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        c.execute('''SELECT s.id, s.created_at, s.location, u.email, er.id as room_id
                     FROM sos_alerts s
                     JOIN users u ON s.user_id = u.id
                     LEFT JOIN emergency_rooms er ON er.sos_alert_id = s.id
                     WHERE s.status = 'active'
                     ORDER BY s.created_at DESC''')
        rows = c.fetchall()
        alerts = []
        for r in rows:
            alerts.append({
                'sos_id': r[0],
                'created_at': r[1],
                'location': r[2],
                'email': r[3],
                'room_id': r[4]
            })
        return jsonify({'success': True, 'alerts': alerts})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        conn.close()


@app.route('/admin/api/sos_messages/<int:room_id>')
@admin_required
def admin_api_sos_messages(room_id):
    """Return JSON array of messages for given emergency room id."""
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    try:
        c.execute('''SELECT em.id, em.user_id, em.message, em.created_at, u.display_name, u.email
                     FROM emergency_messages em
                     JOIN users u ON em.user_id = u.id
                     WHERE em.room_id = ?
                     ORDER BY em.created_at ASC''', (room_id,))
        messages = [{'id': r[0], 'user_id': r[1], 'message': r[2], 'created_at': r[3], 'display_name': r[4], 'email': r[5]} for r in c.fetchall()]
        return jsonify({'success': True, 'messages': messages})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/admin/delete_user/<int:user_id>')
@admin_required
def delete_user(user_id):
    if user_id == session.get('user_id'):
        flash('You cannot delete your own account', 'error')
        return redirect(url_for('admin_dashboard'))
    
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()
    flash('User deleted successfully', 'success')
    return redirect(url_for('admin_dashboard'))

# Error handlers
@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404

@app.route('/admin/export_users')
@admin_required
def export_users():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('''SELECT u.id, u.email, u.role, u.created_at, u.display_name,
                 COUNT(m.id) as mood_entries 
                 FROM users u 
                 LEFT JOIN mood_tracking m ON u.id = m.user_id 
                 GROUP BY u.id''')
    users = c.fetchall()
    conn.close()

    # Create CSV content
    from io import StringIO
    import csv
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Email', 'Role', 'Created At', 'Display Name', 'Mood Entries'])
    writer.writerows(users)

    # Return CSV file
    from flask import make_response
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=users.csv"
    response.headers["Content-type"] = "text/csv"
    return response

@app.route('/admin/backup')
@admin_required
def backup_system():
    import shutil
    from datetime import datetime
    
    # Create backup filename with timestamp
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = f'users.db.backup_{timestamp}'
    
    # Copy current database to backup file
    shutil.copy2('users.db', backup_file)
    
    flash('System backup created successfully', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/analytics')
@admin_required
def view_analytics():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Get mood statistics
    c.execute('''SELECT mood, COUNT(*) as count, 
                 AVG(CASE 
                     WHEN mood = 'excited' THEN 5 
                     WHEN mood = 'happy' THEN 4 
                     WHEN mood = 'neutral' THEN 3 
                     WHEN mood = 'sad' THEN 2 
                     WHEN mood = 'stressed' THEN 1 
                 END) as avg_score
                 FROM mood_tracking 
                 GROUP BY mood''')
    mood_stats = c.fetchall()
    
    # Get user activity
    c.execute('''SELECT COUNT(*) as total_users,
                 COUNT(CASE WHEN created_at >= date('now', '-7 days') THEN 1 END) as new_users
                 FROM users''')
    user_stats = c.fetchone()
    
    conn.close()
    
    return render_template('analytics.html',
                         email=session['email'],
                         role=session.get('role'),
                         mood_stats=mood_stats,
                         user_stats=user_stats)

# === PERSONAL MESSAGING ROUTES ===

@app.route('/messages')
@login_required
def messages_page():
    """Display messages page with conversations list and all users"""
    conn = sqlite3.connect('users.db')
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    user_id = session['user_id']
    # Get conversations (last message with each user)
    # Simpler, SQLite-friendly query: select users who have exchanged messages with current user
    sql = '''
        SELECT u.id as user_id, u.email, u.display_name,
            (SELECT pm2.message FROM personal_messages pm2
             WHERE (pm2.sender_id = ? AND pm2.recipient_id = u.id) OR (pm2.sender_id = u.id AND pm2.recipient_id = ?)
             ORDER BY pm2.created_at DESC LIMIT 1) as last_message,
            (SELECT pm2.created_at FROM personal_messages pm2
             WHERE (pm2.sender_id = ? AND pm2.recipient_id = u.id) OR (pm2.sender_id = u.id AND pm2.recipient_id = ?)
             ORDER BY pm2.created_at DESC LIMIT 1) as last_time,
            (SELECT COUNT(*) FROM personal_messages pm3
             WHERE pm3.recipient_id = ? AND pm3.sender_id = u.id AND pm3.read_status = 0) as unread_count
        FROM users u
        WHERE u.id != ?
          AND EXISTS (
            SELECT 1 FROM personal_messages pm
            WHERE (pm.sender_id = ? AND pm.recipient_id = u.id) OR (pm.sender_id = u.id AND pm.recipient_id = ?)
          )
        ORDER BY last_time DESC
    '''
    params = (user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id)
    try:
        c.execute(sql, params)
    except sqlite3.OperationalError as e:
        app.logger.exception('SQL error in messages_page')
        app.logger.error('SQL: %s', sql)
        app.logger.error('Params: %s', params)
        raise
    
    conversations = [dict(row) for row in c.fetchall()]
    
    # Get all users except current user
    c.execute('SELECT id, email, display_name FROM users WHERE id != ? ORDER BY email', (user_id,))
    all_users = [dict(row) for row in c.fetchall()]
    
    conn.close()
    return render_template('messages.html', conversations=conversations, all_users=all_users)


@app.route('/messages/<int:user_id>')
@login_required
def message_conversation(user_id):
    """Display active conversation with a specific user"""
    conn = sqlite3.connect('users.db')
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    current_user_id = session['user_id']
    
    # Get other user info
    c.execute('SELECT id, email, display_name FROM users WHERE id = ?', (user_id,))
    other_user = c.fetchone()
    if not other_user:
        return redirect(url_for('messages_page'))
    
    # Get all messages between the two users
    c.execute('''
        SELECT id, sender_id, recipient_id, message, created_at FROM personal_messages
        WHERE (sender_id = ? AND recipient_id = ?) OR (sender_id = ? AND recipient_id = ?)
        ORDER BY created_at ASC
    ''', (current_user_id, user_id, user_id, current_user_id))
    
    messages = []
    for row in c.fetchall():
        msg = dict(row)
        msg['is_current_user'] = msg['sender_id'] == current_user_id
        messages.append(msg)
    
    # Mark messages as read
    c.execute('''
        UPDATE personal_messages 
        SET read_status = 1 
        WHERE recipient_id = ? AND sender_id = ?
    ''', (current_user_id, user_id))
    conn.commit()
    
    conn.close()
    
    return render_template('message-conversation.html',
                         other_user_id=user_id,
                         other_user_name=other_user['display_name'] or other_user['email'],
                         other_user_email=other_user['email'],
                         messages=messages)


@app.route('/api/unread_messages_count')
@login_required
def unread_messages_count():
    """Get count of unread personal messages"""
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    c.execute('''
        SELECT COUNT(*) FROM personal_messages 
        WHERE recipient_id = ? AND read_status = 0
    ''', (session['user_id'],))
    
    count = c.fetchone()[0]
    conn.close()
    
    return jsonify({'unread_count': count})

@app.errorhandler(500)
def internal_error(error):
    return render_template('500.html'), 500

if __name__ == '__main__':
    # Use SocketIO's runner so WebSocket events (public chat, typing, online users) work correctly.
    # Flask's app.run does not start the Socket.IO server.
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)