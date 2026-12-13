FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY deai/ deai/
COPY web/ web/

RUN pip install --no-cache-dir -e ".[web]"

EXPOSE 5000

ENV DEAI_HOST=127.0.0.1
CMD ["sh", "-c", "exec gunicorn --bind \"${DEAI_HOST}:${PORT:-5000}\" web.app:app"]
