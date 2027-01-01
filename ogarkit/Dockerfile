FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-pol tesseract-ocr-eng poppler-utils fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
ENV OMP_THREAD_LIMIT=1
RUN pip install --no-cache-dir flask==3.1.2 waitress==3.0.2 qrcode pillow reportlab tzdata requests pypdf==6.1.3 websocket-client==1.9.0
WORKDIR /app
COPY . /app/
CMD ["python", "-u", "app.py"]
