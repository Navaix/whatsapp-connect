FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts
EXPOSE 8091
# api (default) | ingest — one image, role via command
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8091"]
