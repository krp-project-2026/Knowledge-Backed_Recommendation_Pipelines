FROM python:3.12-slim
WORKDIR /app
COPY orchestrator.py ./
COPY modules ./modules
COPY requirements.txt .
COPY fermentation_yield_predictor.py ./
COPY fermentation_yield_predictor.joblib ./
RUN chmod +r /app/fermentation_yield_predictor.joblib; pip install --no-cache-dir --trusted-host pypi.org --trusted-host files.pythonhosted.org --disable-pip-version-check -r requirements.txt
CMD ["python", "orchestrator.py"]