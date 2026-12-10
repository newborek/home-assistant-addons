FROM python:3.12-alpine
RUN apk add --no-cache tzdata
RUN pip install --no-cache-dir flask waitress
COPY app.py /app.py
CMD ["python", "/app.py"]
