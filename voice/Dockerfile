FROM python:3.12-slim
WORKDIR /service
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
RUN pip install --no-cache-dir vosk==0.3.45 fastapi==0.168.0 uvicorn==0.56.0
COPY app.py .
USER 10001:10001
CMD ["python","-m","uvicorn","app:app","--host","0.0.0.0","--port","8091","--no-access-log","--limit-concurrency","12"]
