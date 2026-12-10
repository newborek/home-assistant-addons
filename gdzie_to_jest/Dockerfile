FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir flask waitress qrcode pillow reportlab tzdata
COPY app.py /app/
CMD ["waitress-serve", "--listen=0.0.0.0:8099", "app:app"]
