FROM python:3.11-slim

LABEL org.opencontainers.image.title="Portfolio Tracker"
LABEL org.opencontainers.image.description="Local-first portfolio tracker — Streamlit + yfinance"
LABEL org.opencontainers.image.licenses="MIT"

WORKDIR /app

# System deps (for matplotlib/pandas wheels)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Python deps (cache layer)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# App
COPY . .

# Streamlit defaults
ENV STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

# Persist user data across container restarts
VOLUME ["/app/portfolios"]

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD curl -fs http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app.py"]
