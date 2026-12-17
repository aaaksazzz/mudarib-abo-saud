FROM python:3.15.2-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY . .
RUN python -m compileall -q .
EXPOSE 8080
# Use the same fully-assembled runtime as Procfile: core app + AI analyst + autopilot + AI company.
CMD ["gunicorn","--bind","0.0.0.0:8080","--workers","1","--threads","8","--timeout","240","--graceful-timeout","180","stp_entry:app"]
