# Base Image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install System Dependencies (OCR & Utilities)
# tesseract-ocr: For pytesseract
# poppler-utils: For pdf2image
# build-essential: For compiling python packages
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    tesseract-ocr \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Copy Requirements
COPY requirements.txt .

# Install Python Dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy Source Code
COPY . .

# Expose Streamlit Port
EXPOSE 8501

# Healthcheck
HEALTHCHECK CMD curl --fail http://localhost:8501/_stcore/health || exit 1

# Entrypoint
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
