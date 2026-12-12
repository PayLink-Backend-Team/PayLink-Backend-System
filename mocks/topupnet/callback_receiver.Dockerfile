FROM python:3.14.10-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt

RUN addgroup --system --gid 10001 app \
    && adduser --system --uid 10001 --ingroup app --no-create-home --home /app app
COPY --chown=app:app callback_receiver.py ./

USER app
EXPOSE 8000
CMD ["uvicorn", "callback_receiver:app", "--host", "0.0.0.0", "--port", "8000"]
