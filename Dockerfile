FROM node:24-bookworm-slim AS frontend
WORKDIR /build/web
RUN npm install --global pnpm@11.25.0
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
COPY artifacts/eval/results.json /build/artifacts/eval/results.json
RUN pnpm build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DATABASE_URL=sqlite:////var/lib/bastion/bastion.db
WORKDIR /opt/bastion
COPY pyproject.toml ./
COPY app/ ./app/
RUN python -m pip install --no-cache-dir . \
    && install -d -o 10001 -g 10001 /var/lib/bastion
COPY corpus/ ./corpus/
COPY --from=frontend /build/web/dist/ ./web/dist/
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
