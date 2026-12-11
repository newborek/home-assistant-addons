FROM python:3.12-slim
RUN pip install --no-cache-dir flask==3.1.2 waitress==3.0.2 qrcode pillow reportlab tzdata requests
WORKDIR /app
COPY . /app/
CMD ["python", "-u", "app.py"]
