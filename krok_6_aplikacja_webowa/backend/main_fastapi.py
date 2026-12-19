"""
FastAPI Implementation for Weimar Research Hub (STEP 6)
Matches technical specification: FastAPI + Swagger UI (/docs) + SQLite / PostgreSQL + Universal LLM.
"""

import sys
from pathlib import Path
from typing import List, Optional

CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import (
    FRONTEND_DIR,
    ensure_modules,
    query_auto_consortium,
    query_benchmarks,
    query_explain,
    query_llm_config,
    query_llm_status,
    query_llm_test,
    query_profile_enhance,
    query_proposal,
    query_recommendations,
    query_researcher_detail,
    query_researchers,
    query_stats,
)

app = FastAPI(
    title="Weimar Research Hub API",
    description="Intelligent cross-border research partner discovery across Poland, Germany, and France with RAG + LLM.",
    version="3.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ensure_modules()


class ExplainRequest(BaseModel):
    source_id: str
    target_id: str
    mode: Optional[str] = "complementarity"
    use_llm: Optional[bool] = True


class ProposalRequest(BaseModel):
    researcher_ids: List[str]
    focus_topic: Optional[str] = ""
    use_llm: Optional[bool] = True


class ProfileEnhanceRequest(BaseModel):
    author_id: str


class LLMConfigRequest(BaseModel):
    provider: Optional[str] = "auto"
    api_key: Optional[str] = None
    model: Optional[str] = ""
    ollama_url: Optional[str] = "http://localhost:11434"
    clear_provider: Optional[str] = None


@app.get("/api/researchers")
def get_researchers(
    country: str = "",
    affiliation: str = "",
    domain: str = "",
    field: str = "",
    sort: str = "cited",
    q: str = "",
    min_h: int = 0,
):
    return query_researchers(
        country=country,
        affiliation=affiliation,
        domain=domain,
        field=field,
        sort_by=sort,
        q=q,
        min_h=min_h,
    )


@app.get("/api/researchers/{author_id}")
def get_researcher_detail(author_id: str):
    rec = query_researcher_detail(author_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Researcher not found")
    return rec


@app.get("/api/recommendations")
def get_recommendations(
    source_id: str,
    mode: str = "similarity",
    top_k: int = 6,
    different_country: bool = True,
    country: Optional[str] = None,
    domain: Optional[str] = None,
):
    res = query_recommendations(
        source_id=source_id,
        mode=mode,
        top_k=top_k,
        different_country=different_country,
        country_filter=country,
        domain_filter=domain,
    )
    if res is None:
        raise HTTPException(status_code=400, detail="Invalid source_id")
    return res


@app.post("/api/explain")
def explain_recommendation(payload: ExplainRequest):
    return query_explain(
        payload.source_id,
        payload.target_id,
        payload.mode or "complementarity",
        use_llm=True if payload.use_llm is None else payload.use_llm,
    )


@app.post("/api/proposals")
def generate_proposal_endpoint(payload: ProposalRequest):
    if not (2 <= len(payload.researcher_ids) <= 3):
        raise HTTPException(status_code=400, detail="Please select between 2 and 3 researchers")
    return query_proposal(
        payload.researcher_ids,
        payload.focus_topic or "",
        use_llm=True if payload.use_llm is None else payload.use_llm,
    )


@app.post("/api/profile/enhance")
def profile_enhance_endpoint(payload: ProfileEnhanceRequest):
    return query_profile_enhance(payload.author_id)


@app.get("/api/llm/status")
def llm_status_endpoint():
    return query_llm_status()


@app.post("/api/llm/config")
def llm_config_endpoint(payload: LLMConfigRequest):
    return query_llm_config(payload.model_dump())


@app.post("/api/llm/test")
def llm_test_endpoint(payload: LLMConfigRequest):
    return query_llm_test(payload.model_dump())


@app.get("/api/auto-consortium")
def auto_consortium_endpoint(anchor_id: Optional[str] = None):
    return query_auto_consortium(anchor_id)


@app.get("/api/stats")
def get_stats():
    return query_stats()


@app.get("/api/benchmarks")
def get_benchmarks():
    return query_benchmarks()


if FRONTEND_DIR.exists():
    @app.get("/")
    def serve_index():
        return FileResponse(str(FRONTEND_DIR / "index.html"))

    @app.get("/styles.css")
    def serve_css():
        return FileResponse(str(FRONTEND_DIR / "styles.css"), media_type="text/css")

    @app.get("/app.js")
    def serve_js():
        return FileResponse(str(FRONTEND_DIR / "app.js"), media_type="application/javascript")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main_fastapi:app", host="0.0.0.0", port=8000, reload=True)
