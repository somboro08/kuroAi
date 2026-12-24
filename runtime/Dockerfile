FROM docker:27-cli AS docker-cli

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/runtime
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY runtime ./runtime
EXPOSE 8081
CMD ["uvicorn", "runtime.api:app", "--host", "0.0.0.0", "--port", "8081"]
