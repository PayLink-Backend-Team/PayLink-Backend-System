FROM python:3.14.10-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies
COPY requirements.txt .

RUN python -m pip install --no-cache-dir --upgrade pip && \
    python -m pip install --no-cache-dir -r requirements.txt

# Create a non-root user
RUN addgroup --system --gid 10001 app && \
    adduser --system --uid 10001 --ingroup app \
    --no-create-home --home /app app

# Copy application
COPY --chown=app:app main.py .

# Run as non-root user
USER app

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]