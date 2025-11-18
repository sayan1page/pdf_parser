# Multi-stage build for PDF parsing pipeline
FROM python:3.11-slim as base

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DEBIAN_FRONTEND=noninteractive

# Install system dependencies for PDF processing
RUN apt-get update && apt-get install -y --no-install-recommends \
    libmupdf-dev \
    mupdf-tools \
    ghostscript \
    poppler-utils \
    libgl1 \
    libglx-mesa0 \
    libglib2.0-0 \
    default-jre-headless \
    wget \
    curl \
    gcc \
    g++ \
    make \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Create app directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies (removed --user flag)
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY parse_pdfs.py .
COPY Documents.csv .
COPY . .

# Create output directory
RUN mkdir -p /app/output /app/output/pdfs /app/output/individual

# Create non-root user for security
RUN useradd -m -u 1000 pdfparser && \
    chown -R pdfparser:pdfparser /app

USER pdfparser

# Default command - matches your local command structure
CMD ["python", "parse_pdfs.py", "--urls", "Documents.csv", "--output", "parsed_results.json"]

# Development stage
FROM base as development

USER root

# Install development dependencies
RUN pip install --no-cache-dir \
    pytest \
    pytest-cov \
    pytest-mock \
    pytest-asyncio \
    black \
    flake8 \
    mypy \
    ipython \
    jupyter

USER pdfparser

# Production stage
FROM base as production

USER root

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import sys; sys.exit(0)" || exit 1

USER pdfparser

# Use ENTRYPOINT for production (allows passing additional args)
ENTRYPOINT ["python", "parse_pdfs.py"]
CMD ["--urls", "Documents.csv", "--output", "parsed_results.json"]