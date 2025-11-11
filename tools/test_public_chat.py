#!/usr/bin/env python3
"""
Small smoke-test for public chat using python-socketio client.

What it does:
- Creates a test user (signup) and logs in plus uses the admin account.
- Captures session cookies and uses them for Socket.IO handshake headers.
- Opens two socket clients and emits a message from one; both should receive it.

Run: python tools/test_public_chat.py

Requirements: requests, "python-socketio[client]"
"""
import threading
import time
import requests
import socketio

BASE = 'http://127.0.0.1:5000'

def ensure_user(email, password):
    s = requests.Session()
    # Try signup (ignore if exists)
    s.post(f'{BASE}/signup', data={'email': email, 'password': password})
    # Login
    r = s.post(f'{BASE}/login', data={'email': email, 'password': password}, allow_redirects=False)
    if r.status_code not in (302, 200):
        raise RuntimeError(f'Failed login for {email}: {r.status_code}')
    # Build cookie header
    cookie_header = '; '.join([f'{k}={v}' for k, v in s.cookies.get_dict().items()])
    return cookie_header

def run_client(name, cookie_header, send_message=None):
    sio = socketio.Client()

    @sio.event
    def connect():
        print(f'[{name}] connected')

    @sio.event
    def disconnect():
        print(f'[{name}] disconnected')

    @sio.on('message')
    def on_message(data):
        print(f'[{name}] received message:', data)

    headers = {'Cookie': cookie_header}
    sio.connect(BASE, headers=headers)
    time.sleep(1)
    if send_message:
        sio.emit('message', {'message': send_message})
    # keep connection for a short while to receive messages
    time.sleep(3)
    sio.disconnect()


def main():
    # Admin account created during DB init: admin@mindmendor.com / admin123
    admin_cookie = ensure_user('admin@mindmendor.com', 'admin123')

    # Create a test user
    test_email = 'test_user_for_chat@example.com'
    test_password = 'testpass123'
    user_cookie = ensure_user(test_email, test_password)

    # Run two clients in threads
    t1 = threading.Thread(target=run_client, args=('admin', admin_cookie, 'Hello from admin'))
    t2 = threading.Thread(target=run_client, args=('user', user_cookie, None))

    t1.start()
    time.sleep(0.5)
    t2.start()

    t1.join()
    t2.join()

    print('Smoke test finished')


if __name__ == '__main__':
    main()
