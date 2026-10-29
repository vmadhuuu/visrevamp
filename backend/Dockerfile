FROM python:3.12-slim
WORKDIR /app/backend
COPY backend/pyproject.toml .
COPY backend/app app
COPY backend/migrations migrations
COPY backend/alembic.ini .
COPY sim /app/sim
# CPU wheels: the live HarmonyGNN needs PyTorch, not CUDA.
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu .
ENV PYTHONPATH=/app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
