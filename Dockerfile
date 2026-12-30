FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000 DATA_DIR=/app/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY sellers.yaml .
RUN useradd --create-home bot && mkdir -p /app/data /home/bot/.ssh && chmod 700 /home/bot/.ssh \
    && chown bot /app/data /home/bot/.ssh
USER bot
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers"]
