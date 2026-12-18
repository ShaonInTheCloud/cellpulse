FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    MLFLOW_DISABLE_AGENT_HINT=1 \
    GIT_PYTHON_REFRESH=quiet

WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 cellpulse \
    && useradd --uid 10001 --gid cellpulse --create-home cellpulse \
    && install -d -o cellpulse -g cellpulse /data /app/models /app/runs /tmp/matplotlib

COPY cellpulse/ ./cellpulse/

USER cellpulse:cellpulse
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=2).close()"
CMD ["python", "-m", "cellpulse", "serve", "--host", "0.0.0.0", "--port", "8000"]
