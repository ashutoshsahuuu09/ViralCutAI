# ViralCut AI

**From Raw Footage to Viral-Ready Content.** ViralCut AI is a creator-focused video editing MVP: upload a source video, get speech transcription and scene-aware analysis, choose a style and aspect ratio, and render an actual MP4 with FFmpeg. Engagement guidance is heuristic and never a guarantee of reach or virality.

## What works in this MVP

- React + TypeScript studio and dashboard, registration/login, project list, upload progress, source playback, job progress, analysis report, and render/download flow.
- FastAPI auth with hashed passwords and signed JWTs; per-user project/video/job access; paginated project listing and soft deletion.
- MongoDB Atlas through Beanie and PyMongo Async. Models/indexes are defined for users, projects, videos, analyses, editing jobs/timelines, generated assets, exports, subscriptions, and usage records.
- Private S3 object storage for originals and exports; signed 15-minute preview and download URLs.
- Redis + Celery processing with Whisper transcription, PySceneDetect scene boundaries, an Ollama JSON analysis request, and real FFmpeg aspect-ratio rendering, color profiles, audio normalization, and transcript captions where available.
- Dockerfiles and Compose for the frontend, API, worker, and Redis. MongoDB remains external: configure MongoDB Atlas in `MONGODB_URL`.

The MVP does **not** yet include Google OAuth, billing, an interactive drag-to-edit timeline, automatic silence removal/jump cuts, subject-aware reframing, transitions/B-roll, thumbnail generation, the publishing assistant, or multi-platform publishing. Those features are not represented as working controls. Current style options affect FFmpeg rendering profiles; AI moment suggestions are reviewable and do not yet drive automatic cuts.

For a local-only development session without AWS or Redis, set `STORAGE_BACKEND=local` and `LOCAL_STORAGE_DIRECTORY=./.local-storage`. The API refuses local storage when `ENVIRONMENT` is not `development`. Local files stay outside MongoDB, are served through short-lived signed URLs, and processing runs as in-process FastAPI background tasks (so it stops if the API process exits). If your local MongoDB is a standalone server, set `MONGODB_TRANSACTIONS_ENABLED=false`; Atlas deployments should keep transactions enabled. S3 and Celery/Redis remain the defaults and required production storage/queue backends.

## Local setup

Requirements: Node.js 22+, Python 3.11+, FFmpeg/FFprobe, MongoDB Atlas, AWS S3, Redis, and Ollama with the configured model pulled. For example, install and start Ollama separately and pull the model with `ollama pull qwen2.5-coder:3b`.

1. Copy `.env.example` to `.env`. Set an Atlas connection string, a unique random `JWT_SECRET` of at least 32 characters, AWS credentials, and a private S3 bucket name. Add `http://localhost:5173` to your CORS origins.
2. Set up AWS credentials with least-privilege access to the configured bucket. Keep the bucket private and enable encryption and lifecycle/retention policies appropriate to your content.
3. Start the API and worker infrastructure: `docker compose up --build`. Compose runs Redis; MongoDB Atlas remains the only application database.
4. Open `http://localhost:5173`. API docs are at `http://localhost:8000/docs`; API health is at `/health`.

For frontend-only development, in `frontend/` run `npm ci` and `npm run dev`. For API development, create a Python 3.11 virtual environment, install `backend/requirements.txt`, set `MONGODB_URL`, `DATABASE_NAME`, and `JWT_SECRET`, then run `uvicorn app.main:app --reload` from `backend/`. Run a worker from `backend/` with `celery -A app.workers.celery_app:celery_app worker --loglevel=INFO --concurrency=1`. Ensure `REDIS_URL` points to a running Redis and FFmpeg/FFprobe are on `PATH`.

Uploads currently pass through the API and are limited to 2 GB by default. Large-production uploads should be migrated to multipart S3 presigned uploads with lifecycle-managed temporary objects.

## Configuration

See `.env.example`. Credentials are read from the environment, never embedded in the application. In Docker, `host.docker.internal` lets the worker reach Ollama on Docker Desktop; on Linux configure a reachable private Ollama endpoint or override `OLLAMA_BASE_URL`. Ollama must return the requested JSON schema; invalid responses fail the job rather than generating mock analysis.

## API outline

- `POST /api/auth/register`, `/login`, `/refresh`; `GET /api/auth/me`
- `POST /api/projects`; `GET /api/projects?limit=20&offset=0`; `GET/PATCH/DELETE /api/projects/{id}`
- `POST /api/videos/upload`; `GET/DELETE /api/videos/{id}`
- `POST/GET /api/analysis/{video_id}`
- `POST /api/editing/export`; `GET /api/editing/jobs/{job_id}`; `GET /api/editing/jobs/{job_id}/download`

All non-health endpoints require a bearer access token. MongoDB stores metadata and object keys only; source video bytes live in S3.

## Deployment notes

- **Atlas:** create a database user with only the required database permissions, restrict network access to deployment egress, and use the Atlas SRV connection string in `MONGODB_URL`.
- **S3:** create a private bucket in the configured region, enable encryption and block public access, and grant the EC2 task role only the required `GetObject`, `PutObject`, and `DeleteObject` actions for the application key prefix. Prefer an EC2 IAM role over long-lived access keys.
- **EC2:** deploy the API and Celery worker with Docker Compose or an equivalent orchestrator. Keep Redis private, terminate TLS at an HTTPS reverse proxy/load balancer, restrict API ingress, persist Redis only if needed, configure logs/alerts/backups, and set production CORS origins. Do not expose Ollama publicly.
- **Vercel:** build `frontend/` with `VITE_API_URL` set to the HTTPS API origin. Add that exact origin to backend `CORS_ORIGINS`.
- Use a production secret manager for MongoDB/JWT/AWS values. Rotate secrets, set upload/storage retention limits, and monitor queue depth, worker memory, and failed jobs; Whisper and FFmpeg are resource intensive.

## Development status

The initial end-to-end path is implemented. Publishing assets, billing, editable cut lists, silence removal, dynamic subject tracking, and advanced transitions/effects remain future work; no fake analysis or render result is returned for these.
