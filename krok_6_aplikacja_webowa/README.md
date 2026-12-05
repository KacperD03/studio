# Step 6: Weimar Research Hub — Web Application

Full English cross-border research partner discovery platform connecting **825 researchers** across **9 universities** in **Poland, Germany, and France**.

## Architecture
- **Backend REST API:**
  - [`backend/app.py`](backend/app.py) — Flask server (with automatic zero-dependency `ThreadingHTTPServer` fallback) running on port `5000`.
  - [`backend/main_fastapi.py`](backend/main_fastapi.py) — FastAPI server with automatic OpenAPI/Swagger documentation at `/docs` (port `8000`).
- **API Endpoints:**
  - `GET /api/researchers` — Live search across names, institutions, domains, competencies, topics & paper titles, with filtering and sorting.
  - `GET /api/researchers/<id>` — Full researcher dossier with English biography, ORCID, co-authors, publications, and reconstructed abstracts.
  - `GET /api/recommendations` — Supports `mode=similarity`, `mode=complementarity`, and `mode=compare` (dual side-by-side matrix) with detailed score breakdowns.
  - `POST /api/explain` — Evidence-grounded RAG explanations citing concrete publications, abstract excerpts, and bridge keywords.
  - `POST /api/proposals` — Grant proposal synthesizer (WP1–WP4, 36-month roadmap, outcomes, optional custom `focus_topic`).
  - `GET /api/auto-consortium` — Automatically assembles a trilateral, multi-domain PL–DE–FR Weimar Triangle consortium.
  - `GET /api/stats` & `GET /api/benchmarks` — Corpus statistics and 24-scenario quantitative evaluation metrics (`Precision@5`, `Precision@10`, `MAP@10`).
- **Frontend (`frontend/index.html`, `frontend/styles.css`, `frontend/app.js`):**
  - Bespoke editorial Vanilla CSS design system + modular Vanilla JS SPA (zero CDN framework runtime overhead, print/PDF-ready stylesheet).

## How to Run
```bash
# Option 1: Built-in / Flask server (port 5000)
python krok_6_aplikacja_webowa/backend/app.py

# Option 2: FastAPI + Swagger UI (port 8000)
uvicorn main_fastapi:app --app-dir krok_6_aplikacja_webowa/backend --host 0.0.0.0 --port 8000
```
Open **`http://localhost:5000`** (or **`http://localhost:8000`** + **`/docs`** for FastAPI).
