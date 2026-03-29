FROM python:3.12-slim
WORKDIR /app
COPY incubator_actuator_connector.py ./
COPY modules ./modules
COPY incubator_reconfiguration_workflow.py ./
COPY orchestrator.py ./
COPY incubator_anomaly_detector.py ./
COPY incubator_safety_monitor.py ./
COPY incubator_adaptive_setpoint_controller.py ./
COPY requirements.txt .
RUN pip install --no-cache-dir --trusted-host pypi.org --trusted-host files.pythonhosted.org --disable-pip-version-check -r requirements.txt
CMD ["python", "orchestrator.py"]