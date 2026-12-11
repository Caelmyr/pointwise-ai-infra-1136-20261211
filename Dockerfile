FROM python:3.11-slim
WORKDIR /srv
ENV PYTHONPATH=/srv/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY src ./src
RUN mkdir /worklog
EXPOSE 8080
CMD ["python3", "-m", "gaugewire", "--log", "/worklog/inspection.json", "serve", "--host", "0.0.0.0", "--port", "8080"]
