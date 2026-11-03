FROM node:24-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 ca-certificates && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --create-home builder
COPY runner.py /opt/thinkgrow/runner.py
ENTRYPOINT ["python3", "/opt/thinkgrow/runner.py"]
