import sqlite3

user_id = 1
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

conn = sqlite3.connect('users.db')
conn.row_factory = sqlite3.Row
c = conn.cursor()
try:
    c.execute(sql, (user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id))
    rows = c.fetchall()
    print('OK, rows:', len(rows))
    for r in rows[:5]:
        print(dict(r))
except Exception as e:
    import traceback
    traceback.print_exc()
finally:
    conn.close()
