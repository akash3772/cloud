# Personal Messaging Integration Instructions

## Overview
This file contains the exact code snippets that need to be manually added to `app.py` to integrate the personal 1-to-1 messaging system. Due to tool restrictions, these changes must be made manually.

---

## Step 1: Add Personal Messages Table to `init_db()`

**Location:** In `app.py`, find the `init_db()` function (line ~39-192). After the `emergency_messages` table creation (around line ~150), add:

```python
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
```

**Exact placement:** Right after this line (around line 150):
```python
    c.execute('''CREATE TABLE IF NOT EXISTS emergency_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    room_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (room_id) REFERENCES emergency_rooms(id),
                    FOREIGN KEY (user_id) REFERENCES users(id))''')
```

And before:
```python
    # Create admin user if not exists
    admin_email = "admin@mindmendor.com"
```

---

## Step 2: Add Flask Routes for Personal Messaging

**Location:** In `app.py`, find a good place to add these routes. Suggested: after the `admin_analytics()` route (search for `@app.route('/admin/api/analytics')`). Add these three routes:

```python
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
    c.execute('''
        SELECT DISTINCT
            CASE 
                WHEN sender_id = ? THEN recipient_id 
                ELSE sender_id 
            END as user_id,
            u.email,
            u.display_name,
            (SELECT message FROM personal_messages 
             WHERE (sender_id = ? AND recipient_id = CASE WHEN sender_id = ? THEN recipient_id ELSE sender_id END)
                OR (recipient_id = ? AND sender_id = CASE WHEN sender_id = ? THEN recipient_id ELSE sender_id END)
             ORDER BY created_at DESC LIMIT 1) as last_message,
            (SELECT created_at FROM personal_messages 
             WHERE (sender_id = ? AND recipient_id = CASE WHEN sender_id = ? THEN recipient_id ELSE sender_id END)
                OR (recipient_id = ? AND sender_id = CASE WHEN sender_id = ? THEN recipient_id ELSE sender_id END)
             ORDER BY created_at DESC LIMIT 1) as last_time,
            (SELECT COUNT(*) FROM personal_messages 
             WHERE recipient_id = ? AND sender_id = CASE WHEN sender_id = ? THEN recipient_id ELSE sender_id END AND read_status = 0) > 0 as is_from_other
        FROM personal_messages
        WHERE sender_id = ? OR recipient_id = ?
        JOIN users u ON u.id = (CASE WHEN sender_id = ? THEN recipient_id ELSE sender_id END)
        ORDER BY last_time DESC
    ''', (user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id))
    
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
```

---

## Step 3: Add Socket.IO Handler for Real-Time Messaging

**Location:** In `app.py`, find the Socket.IO handlers section (search for `@socketio.on('message')`). After the `private_message` handler (around line ~1100), add:

```python
@socketio.on('send_personal_message')
def handle_personal_message(data):
    """Handle personal message sending via Socket.IO"""
    user_id = session.get('user_id')
    if not user_id:
        return
    
    recipient_id = data.get('recipient_id')
    message = data.get('message', '').strip()
    
    if not message or not recipient_id:
        return
    
    # Save to database
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    
    c.execute('''
        INSERT INTO personal_messages (sender_id, recipient_id, message, read_status)
        VALUES (?, ?, ?, 0)
    ''', (user_id, recipient_id, message))
    
    conn.commit()
    conn.close()
    
    # Get current timestamp for client display
    timestamp = datetime.now().strftime('%H:%M:%S')
    
    # Emit to sender (confirmation)
    emit('personal_message_sent', {
        'sender_id': user_id,
        'recipient_id': recipient_id,
        'message': message,
        'created_at': timestamp
    })
    
    # Emit to recipient (if they're connected)
    if recipient_id in user_socket_sids:
        for sid in user_socket_sids[recipient_id]:
            emit('personal_message_received', {
                'sender_id': user_id,
                'recipient_id': recipient_id,
                'message': message,
                'created_at': timestamp
            }, room=sid)
```

---

## Step 4: Update Navbar in `base.html`

**Location:** In `templates/base.html`, find the navbar section (search for `<nav class="navbar">`). Add this link in the navbar menu (after the Chat or Public Chat link):

```html
<!-- Messages Link with Unread Badge -->
<li class="nav-item">
  <a class="nav-link" href="{{ url_for('messages_page') }}">
    <i class="fas fa-envelope"></i> Messages
    <span id="unreadBadge" class="badge bg-danger" style="display: none;">0</span>
  </a>
</li>
```

And add this script (in the `<script>` section of base.html, after the Socket.IO initialization):

```javascript
// Update unread messages badge
function updateUnreadBadge() {
  fetch('/api/unread_messages_count')
    .then(r => r.json())
    .then(data => {
      const badge = document.getElementById('unreadBadge');
      if (data.unread_count > 0) {
        badge.textContent = data.unread_count;
        badge.style.display = 'inline-block';
      } else {
        badge.style.display = 'none';
      }
    });
}

// Update badge on page load and every 30 seconds
window.addEventListener('load', updateUnreadBadge);
setInterval(updateUnreadBadge, 30000);

// Update badge when personal message arrives
if (mmSocket) {
  mmSocket.on('personal_message_received', updateUnreadBadge);
}
```

---

## Step 5: Delete the Reference Files (Optional)

Once you've integrated the code, you can delete these temporary reference files:
- `personal_messages_patch.py`
- `add_messaging_guide.txt`
- `INTEGRATION_INSTRUCTIONS.md` (this file)

---

## Testing

After integration:

1. **Restart Flask:** Stop and start the app
2. **Navigate to Messages:** Click `/messages` or the Messages link in navbar
3. **Test sending message:** 
   - Click "Message" on a user or use the "New Message" modal
   - Type a message and send
   - Message should appear in real-time on recipient's side (if they have message-conversation.html open)
4. **Check database:** Verify messages are saved in `users.db` in the `personal_messages` table
5. **Test unread badge:** Verify the badge count updates correctly

---

## Troubleshooting

**"NameError: name 'message_conversation' is not defined"**
- You added the route correctly

**Messages not appearing in real-time**
- Check that Socket.IO is initialized in base.html (should already be there)
- Check browser console for JavaScript errors

**Database error: "no such table: personal_messages"**
- Run: `rm users.db` and restart Flask to recreate all tables with the new schema

**Unread badge not showing**
- Verify the `/api/unread_messages_count` route was added correctly
- Check browser console for 404 errors
