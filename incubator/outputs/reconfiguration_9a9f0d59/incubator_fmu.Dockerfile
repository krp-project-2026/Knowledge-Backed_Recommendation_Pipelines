FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
COPY telemetry_train.csv ./
COPY modules ./modules
COPY fmu_orchestrator.py ./
COPY incubator_fmu.py ./
RUN pip install --no-cache-dir --trusted-host pypi.org --trusted-host files.pythonhosted.org --disable-pip-version-check -r requirements.txt
CMD ["python", "fmu_orchestrator.py"]