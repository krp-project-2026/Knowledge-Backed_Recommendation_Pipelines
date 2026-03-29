FROM python:3.12-slim
WORKDIR /app
COPY modules ./modules
COPY fermentation_fmu.py ./
COPY fmu_orchestrator.py ./
COPY telemetry_train.csv ./
COPY requirements.txt .
RUN pip install --no-cache-dir --trusted-host pypi.org --trusted-host files.pythonhosted.org --disable-pip-version-check -r requirements.txt
CMD ["python", "fmu_orchestrator.py"]