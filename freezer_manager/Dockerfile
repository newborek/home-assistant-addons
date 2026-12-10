FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir flask==3.1.2 requests==2.32.5 waitress==3.0.2 Pillow==12.1.1
WORKDIR /app
COPY app.py /app/
CMD ["python", "-u", "app.py"]
