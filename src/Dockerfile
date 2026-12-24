# One image for every part of the app; each Kubernetes object picks its script.
# Built in Azure for Arm nodes: az acr build --platform linux/arm64 (see deploy-app.ps1).
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001
ENTRYPOINT ["python"]
CMD ["api.py"]
