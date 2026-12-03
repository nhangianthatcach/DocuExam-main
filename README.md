# DocuExam AI

AI-powered Web Platform for automated exam generation and short-essay grading from documents using **Hybrid RAG** (`pgvector` + PostgreSQL `tsvector` + Reciprocal Rank Fusion) and **Structured Output** (`gemini-2.5-flash` + `gemini-embedding-001` + `rapidfuzz` citation verification).

## Architecture

- **Backend (`/backend`):** Clean Architecture (`Presentation -> Application -> Domain <- Infrastructure`) with Python 3.11+, FastAPI, SQLAlchemy 2.0 (Async), Alembic, Celery, Redis, PostgreSQL 16 + `pgvector`.
- **Frontend (`/frontend`):** Feature-Sliced Design with React 19, TypeScript (strict), Vite, Tailwind CSS, TanStack Query v5, Zustand, React Router v7, Recharts.
- **Infrastructure:** Docker & Docker Compose (`frontend`, `backend`, `celery_worker`, `postgres`, `redis`).

## Quick Start

1. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Start all services:
   ```bash
   docker compose up --build
   ```
3. Access:
   - Frontend: `http://localhost:5173`
   - Backend API Docs: `http://localhost:8000/docs`
