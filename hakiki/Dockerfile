FROM python:3.13-slim
WORKDIR /app
COPY . .
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1
# The desk page is generated at build time so the first request is not the slow one.
RUN python scripts/demo_desk.py
EXPOSE 8080
CMD ["python", "-m", "hakiki.server"]
