# Dockerfile for deploying the Flask + Flask-SocketIO app
# Uses eventlet so Socket.IO works correctly
FROM python:3.11-slim

# set workdir
WORKDIR /app

# system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# copy project
COPY . /app

# install python deps
RUN pip install --upgrade pip setuptools wheel && \
    pip install -r requirements.txt

ENV PORT=5000
EXPOSE ${PORT}

# Use the built-in socketio runner (eventlet) - app.py calls socketio.run
CMD ["python", "app.py"]
