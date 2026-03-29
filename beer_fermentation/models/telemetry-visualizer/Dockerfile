FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
COPY app.py .
COPY templates ./templates
COPY static ./static

EXPOSE 8080

RUN pip install --no-cache-dir --trusted-host pypi.org --trusted-host files.pythonhosted.org --disable-pip-version-check --no-cache-dir -r requirements.txt

CMD ["python", "app.py"]