# Weimar Research Hub

Intelligent cross-border scientific partner discovery system connecting researchers across **Poland, Germany, and France (Weimar Triangle)** from **all scientific disciplines**, powered by OpenAlex data, semantic embeddings, **RAG + LLM**, and consortium grant proposal synthesis.

## Scale & Data Coverage
- **825 researchers** from **9 universities** (`PL=272`, `DE=275`, `FR=278`) across **25 OpenAlex disciplines** (9 primary domains).
- **Poland:** AGH University of Krakow, University of Warsaw (UW), Warsaw University of Technology (PW).
- **Germany:** Technical University of Munich (TUM), Heidelberg University, Humboldt University of Berlin.
- **France:** Sorbonne University, Paris-Saclay University, École Normale Supérieure (ENS).
- **4,074 publications** (**3,358 reconstructed abstracts**), stored in JSON and SQLite (`data/weimar.db`, PostgreSQL schema in `database/schema.sql`).

## Quick Start (Web App + Live LLM)

```bash
python krok_6_aplikacja_webowa/backend/app.py
```
Open **`http://localhost:5000`** in your browser *(or run FastAPI + Swagger `/docs`: `uvicorn main_fastapi:app --app-dir krok_6_aplikacja_webowa/backend --port 8000`)*.

### Connecting a Free Live LLM (30 seconds)
Click **`LLM Setup`** in the top-right corner of the app (or copy `.env.example` to `.env`):
1. **Groq API (Recommended — Free, no credit card, ~0.5s response, automatic multi-model fallback):** get a free key at `https://console.groq.com/keys`.
2. **Google Gemini API (Free, no credit card):** get a free key at `https://aistudio.google.com/apikey`.
3. **OpenRouter (Free models via `openrouter/free`):** `https://openrouter.ai/keys`.
4. **Ollama (100% local, unlimited requests/day, offline):** install from `https://ollama.com` and run `ollama pull llama3.2`.

Live LLM powers:
- **Profile Synthesis (Step 2):** *Synthesize with LLM* inside any scholar's dossier.
- **Evidence-Grounded RAG Explainability (Step 4):** *Explain (RAG)* + *Inspect RAG Context* in Matchmaker.
- **Full Grant Proposal Synthesis (Step 5):** *Generate Proposal* (title, acronym, rationale, WP1–WP4, roadmap, outcomes).

## Project Modules

| Step | Folder / File | Command | Description |
| :---: | :--- | :--- | :--- |
| **1** | `krok_1_pozyskanie_danych/` | `python krok_1_pozyskanie_danych/check_data.py` | OpenAlex acquisition & abstract reconstruction |
| **2** | `krok_2_profilowanie/` | `python krok_2_profilowanie/test_profiling.py` | Competencies, biographies, 128-D embeddings & LLM portrait |
| **3** | `krok_3_rekomendacje/` | `python krok_3_rekomendacje/test_recommendations.py` | Topic Similarity & Skill Complementarity engines |
| **4** | `krok_4_uzasadnienia/` | `python krok_4_uzasadnienia/test_explain.py` | Publication-grounded RAG + live LLM explanations |
| **5** | `krok_5_propozycje/` | `python krok_5_propozycje/test_proposals.py` | LLM consortium grant proposal generator (WP1–WP4) |
| **6** | `krok_6_aplikacja_webowa/` | `python krok_6_aplikacja_webowa/backend/app.py` | English web app (Flask/stdlib + FastAPI `/docs`) |
| **7** | `krok_7_eksperymenty/` | `python krok_7_eksperymenty/run_experiments.py` | 24 scenarios, P@5 (88.3%), P@10, MAP@10 (90.9%) |
| **LLM** | `llm_client.py` | Configured via UI (`LLM Setup`) or `.env` | Universal zero-dependency LLM router (Groq/Gemini/OpenRouter/Ollama/OpenAI) |
