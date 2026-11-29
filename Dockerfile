FROM python:3.12-alpine

WORKDIR /app

# Ensure unbuffered logs
ENV PYTHONUNBUFFERED=1

COPY . /app

# The daemon operates entirely on Python standard library
RUN mkdir -p /app/logs

VOLUME ["/app/logs"]

CMD ["python", "main.py"]
