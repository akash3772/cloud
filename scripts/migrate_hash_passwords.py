import sqlite3
import hashlib
import shutil
import os

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'users.db')
DB_PATH = os.path.abspath(DB_PATH)
BACKUP_PATH = DB_PATH + '.bak'

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def is_probably_hashed(pw: str) -> bool:
    # SHA-256 hex digest is 64 hex chars
    if not isinstance(pw, str):
        return False
    if len(pw) != 64:
        return False
    try:
        int(pw, 16)
        return True
    except ValueError:
        return False

if __name__ == '__main__':
    if not os.path.exists(DB_PATH):
        print('users.db not found at', DB_PATH)
        raise SystemExit(1)

    # Backup DB
    print('Backing up', DB_PATH, '->', BACKUP_PATH)
    shutil.copy2(DB_PATH, BACKUP_PATH)

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Ensure table exists
    try:
        c.execute("SELECT id, email, password FROM users")
    except sqlite3.OperationalError as e:
        print('Error reading users table:', e)
        conn.close()
        raise
    # Add created_at column if missing (admin_dashboard expects it)
    c.execute("PRAGMA table_info(users)")
    cols = [row[1] for row in c.fetchall()]
    if 'created_at' not in cols:
        print('Adding created_at column to users table')
        try:
            # SQLite does not allow adding a column with a non-constant default in ALTER TABLE,
            # so add the column without default then populate it with the current timestamp.
            c.execute("ALTER TABLE users ADD COLUMN created_at TIMESTAMP")
            c.execute("UPDATE users SET created_at = datetime('now') WHERE created_at IS NULL")
            conn.commit()
        except Exception as e:
            print('Failed to add created_at column:', e)
    users = c.fetchall()
    updated = 0
    for user in users:
        user_id, email, pw = user
        if not is_probably_hashed(pw):
            new_pw = hash_password(pw)
            print(f"Hashing password for {email} (id={user_id})")
            c.execute('UPDATE users SET password = ? WHERE id = ?', (new_pw, user_id))
            updated += 1

    conn.commit()
    conn.close()

    print(f'Done. Updated {updated} user(s). A backup was written to {BACKUP_PATH}')
