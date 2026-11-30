FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY tests ./tests
ENTRYPOINT ["navwatch"]
CMD ["--start", "2024-05-01", "--end", "2024-06-14", "--out", "results"]
