# Personal Messages Database Schema Addition
# Add this to init_db() after the emergency_messages table creation:

# Personal direct messages between users
c.execute('''CREATE TABLE IF NOT EXISTS personal_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL,
                recipient_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                read_status BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (sender_id) REFERENCES users(id),
                FOREIGN KEY (recipient_id) REFERENCES users(id))''')

# Add these routes to app.py:

@app.route('/messages')
@login_required
def messages():
    """Display list of users and conversation history"""
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Get all users except current user
    c.execute('SELECT id, email, display_name FROM users WHERE id != ? ORDER BY email', (session['user_id'],))
    all_users = c.fetchall()
    
    # Get unique conversations (users who have sent/received messages)
    c.execute('''SELECT DISTINCT 
                    CASE WHEN sender_id = ? THEN recipient_id ELSE sender_id END as other_user_id
                 FROM personal_messages
                 WHERE sender_id = ? OR recipient_id = ?
                 ORDER BY created_at DESC''',
             (session['user_id'], session['user_id'], session['user_id']))
    conversation_ids = [row[0] for row in c.fetchall()]
    
    conversations = []
    for user_id in conversation_ids:
        c.execute('SELECT id, email, display_name FROM users WHERE id = ?', (user_id,))
        user = c.fetchone()
        if user:
            # Get last message
            c.execute('''SELECT message, created_at, sender_id FROM personal_messages
                        WHERE (sender_id = ? AND recipient_id = ?) OR (sender_id = ? AND recipient_id = ?)
                        ORDER BY created_at DESC LIMIT 1''',
                     (session['user_id'], user_id, user_id, session['user_id']))
            last_msg = c.fetchone()
            conversations.append({
                'user_id': user[0],
                'email': user[1],
                'display_name': user[2],
                'last_message': last_msg[0] if last_msg else 'No messages',
                'last_time': last_msg[1] if last_msg else None,
                'is_from_other': last_msg[2] != session['user_id'] if last_msg else False
            })
    
    conn.close()
    return render_template('messages.html', 
                         email=session.get('email'),
                         role=session.get('role'),
                         all_users=all_users,
                         conversations=conversations)

@app.route('/messages/<int:user_id>')
@login_required
def message_conversation(user_id):
    """Display conversation with specific user"""
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    # Verify user exists
    c.execute('SELECT id, email, display_name FROM users WHERE id = ?', (user_id,))
    other_user = c.fetchone()
    if not other_user:
        flash('User not found', 'error')
        return redirect(url_for('messages'))
    
    # Get message history
    c.execute('''SELECT id, sender_id, message, created_at FROM personal_messages
                WHERE (sender_id = ? AND recipient_id = ?) OR (sender_id = ? AND recipient_id = ?)
                ORDER BY created_at ASC''',
             (session['user_id'], user_id, user_id, session['user_id']))
    messages_list = [
        {
            'id': row[0],
            'sender_id': row[1],
            'message': row[2],
            'created_at': row[3],
            'is_current_user': row[1] == session['user_id']
        }
        for row in c.fetchall()
    ]
    
    # Mark messages as read
    c.execute('UPDATE personal_messages SET read_status = 1 WHERE recipient_id = ? AND sender_id = ?',
             (session['user_id'], user_id))
    conn.commit()
    conn.close()
    
    return render_template('message-conversation.html',
                         email=session.get('email'),
                         role=session.get('role'),
                         other_user_id=user_id,
                         other_user_name=other_user[2] or other_user[1],
                         other_user_email=other_user[1],
                         messages=messages_list)

@socketio.on('send_personal_message')
def handle_personal_message(data):
    """Handle personal message via Socket.IO"""
    if 'user_id' not in session:
        return
    
    recipient_id = data.get('recipient_id')
    message = data.get('message', '').strip()
    
    if not recipient_id or not message:
        return
    
    sender_id = session['user_id']
    
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    try:
        # Save message
        c.execute('''INSERT INTO personal_messages (sender_id, recipient_id, message, created_at)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP)''',
                 (sender_id, recipient_id, message))
        conn.commit()
        
        # Get sender info
        c.execute('SELECT email, display_name FROM users WHERE id = ?', (sender_id,))
        sender = c.fetchone()
        
        payload = {
            'sender_id': sender_id,
            'sender_name': sender[1] or sender[0],
            'recipient_id': recipient_id,
            'message': message,
            'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        # Emit to recipient's connected sockets (direct)
        recipient_sids = user_socket_sids.get(recipient_id, set())
        for sid in list(recipient_sids):
            try:
                socketio.emit('personal_message_received', payload, to=sid)
            except Exception:
                pass
        
        # Also emit back to sender
        emit('personal_message_sent', payload)
        
    finally:
        conn.close()

@app.route('/api/unread_messages_count')
@login_required
def unread_messages_count():
    """Get count of unread messages for current user"""
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    c.execute('SELECT COUNT(*) FROM personal_messages WHERE recipient_id = ? AND read_status = 0',
             (session['user_id'],))
    count = c.fetchone()[0]
    conn.close()
    
    return jsonify({'unread_count': count})
