"""
REST API Server for Weimar Research Hub (STEP 6 — Full English Platform)
Provides endpoints for:
- Researcher directory search, filtering (country, institution, domain, field, h-index) & sorting
- Full researcher dossiers with reconstructed OpenAlex abstracts and ORCID metadata
- Dual-mode partner recommendations (Topic Similarity, Skill Complementarity & Side-by-Side Comparison)
- RAG evidence-grounded recommendation explanations citing concrete publications
- Consortium builder (including auto-assembled PL–DE–FR teams) & grant proposal generator (WP1–WP4)
- Platform analytics & 24-scenario benchmark evaluation explorer

Runs seamlessly with Flask when installed, or automatically falls back to Python's
built-in ThreadingHTTPServer (zero external dependency fallback).
"""

import csv
import json
import os
import random
import sys
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from krok_3_rekomendacje.recommend import PartnerRecommender
from krok_4_uzasadnienia.explain import RecommendationExplainer
from krok_5_propozycje.generate_proposals import ProposalGenerator
from llm_client import llm_client

FRONTEND_DIR = CURRENT_DIR.parent / "frontend"
BENCHMARK_CSV = ROOT_DIR / "krok_7_eksperymenty" / "wyniki_eksperymentow.csv"

GOAL_TRANSLATIONS = {
    "AI i Algorytmy (PL)": "AI & Algorithms (PL)",
    "AI + Medycyna / Fizyka (DE)": "AI + Medicine / Physics (DE)",
    "Medycyna Kliniczna (DE)": "Clinical Medicine (DE)",
    "Medycyna + Neurobiologia / AI (FR)": "Medicine + Neurobiology / AI (FR)",
    "Biologia Molekularna i Genetyka (FR)": "Molecular Biology & Genetics (FR)",
    "Biotechnologia + Medycyna / Chemia (PL)": "Biotechnology + Medicine / Chemistry (PL)",
    "Fizyka Kwantowa i Cząstek (PL)": "Quantum & Particle Physics (PL)",
    "Fizyka + Materiały / Informatyka (FR)": "Physics + Materials / Computer Science (FR)",
    "Chemia Stosowana i Kataliza (DE)": "Applied Chemistry & Catalysis (DE)",
    "Chemia + Inżynieria Materiałowa / Środowisko (PL)": "Chemistry + Materials / Environmental Science (PL)",
    "Nanomateriały i Kompozyty (FR)": "Nanomaterials & Composites (FR)",
    "Materiały + Fizyka / Inżynieria (DE)": "Materials + Physics / Engineering (DE)",
    "Inżynieria i Diagnostyka Maszyn (PL)": "Engineering & Diagnostics (PL)",
    "Inżynieria + AI / Materiały / Energia (DE)": "Engineering + AI / Materials / Energy (DE)",
    "Matematyka Stosowana i Analiza (FR)": "Applied Mathematics & Analysis (FR)",
    "Matematyka + Informatyka / Ekonomia (PL)": "Mathematics + Computer Science / Economics (PL)",
    "Nauki o Środowisku i Klimat (DE)": "Environmental Science & Climate (DE)",
    "Środowisko + Ekonomia / Biologia (FR)": "Environment + Economics / Biology (FR)",
    "Neuronauka Poznawcza (DE)": "Cognitive Neuroscience (DE)",
    "Neuronauka + AI / Medycyna (PL)": "Neuroscience + AI / Medicine (PL)",
    "Nauki Społeczne i Polityka Publiczna (FR)": "Social Sciences & Public Policy (FR)",
    "Nauki Społeczne + AI / Środowisko (PL)": "Social Sciences + AI / Environment (PL)",
    "Ekonomia i Ekonometria (DE)": "Economics & Econometrics (DE)",
    "Ekonomia + Matematyka / Informatyka (FR)": "Economics + Mathematics / Computer Science (FR)",
}

EVALUATED_PROPOSALS = [
    {"id": 1, "acronym": "WEIMAR-PHYS-BIO-MED", "coherence": 4.8, "roles": 5.0, "innovation": 4.5, "feasibility": 5.0, "overall": 4.84},
    {"id": 2, "acronym": "WEIMAR-AI-PHYS-MED", "coherence": 4.8, "roles": 5.0, "innovation": 5.0, "feasibility": 5.0, "overall": 4.95},
    {"id": 3, "acronym": "WEIMAR-SOC-MED-ECO", "coherence": 4.8, "roles": 5.0, "innovation": 5.0, "feasibility": 5.0, "overall": 4.95},
    {"id": 4, "acronym": "WEIMAR-ENG-BIO", "coherence": 4.8, "roles": 5.0, "innovation": 4.3, "feasibility": 4.5, "overall": 4.65},
    {"id": 5, "acronym": "WEIMAR-MAT-BIO-ENG", "coherence": 4.8, "roles": 5.0, "innovation": 5.0, "feasibility": 5.0, "overall": 4.95},
    {"id": 6, "acronym": "WEIMAR-BIO-ECO-SOC", "coherence": 4.8, "roles": 5.0, "innovation": 5.0, "feasibility": 5.0, "overall": 4.95},
    {"id": 7, "acronym": "WEIMAR-MED-ECO-MAT", "coherence": 4.8, "roles": 5.0, "innovation": 4.5, "feasibility": 5.0, "overall": 4.84},
    {"id": 8, "acronym": "WEIMAR-MED-PHYS", "coherence": 4.8, "roles": 5.0, "innovation": 4.3, "feasibility": 4.5, "overall": 4.65},
    {"id": 9, "acronym": "WEIMAR-MAT-BIO-MED", "coherence": 4.8, "roles": 5.0, "innovation": 5.0, "feasibility": 5.0, "overall": 4.95},
    {"id": 10, "acronym": "WEIMAR-BIO-ECO-PHYS", "coherence": 4.8, "roles": 5.0, "innovation": 5.0, "feasibility": 5.0, "overall": 4.95},
]

# Global module instances
recommender = None
explainer = None
proposal_gen = None


def ensure_modules():
    global recommender, explainer, proposal_gen
    if recommender is None:
        recommender = PartnerRecommender()
    if explainer is None:
        explainer = RecommendationExplainer()
    if proposal_gen is None:
        proposal_gen = ProposalGenerator()


def _strip_embedding(record):
    rec = dict(record)
    rec.pop("embedding", None)
    return rec


def query_researchers(country="", affiliation="", domain="", field="", sort_by="cited", q="", min_h=0):
    ensure_modules()
    ql = (q or "").lower().strip()
    try:
        min_h_val = int(min_h) if min_h else 0
    except ValueError:
        min_h_val = 0

    filtered = []
    for r in recommender.researchers:
        if country and r.get("country") != country:
            continue
        if affiliation and r.get("affiliation") != affiliation:
            continue
        if domain and r.get("primary_domain") != domain:
            continue
        if field and r.get("field") != field:
            continue
        if min_h_val and r.get("h_index", 0) < min_h_val:
            continue
        if ql:
            searchable = " ".join([
                r.get("name", ""),
                r.get("affiliation", ""),
                r.get("affiliation_full", ""),
                r.get("field", ""),
                r.get("subfield", ""),
                r.get("primary_domain", ""),
                " ".join(r.get("topics", [])),
                " ".join(r.get("competencies", [])),
                " ".join(p.get("title", "") for p in r.get("publications", [])[:3]),
            ]).lower()
            if ql not in searchable:
                continue

        pubs = r.get("publications", [])
        filtered.append({
            "openalex_id": r.get("openalex_id"),
            "name": r.get("name"),
            "orcid": r.get("orcid"),
            "country": r.get("country"),
            "affiliation": r.get("affiliation"),
            "affiliation_full": r.get("affiliation_full") or r.get("affiliation"),
            "city": r.get("city"),
            "field": r.get("field"),
            "subfield": r.get("subfield"),
            "primary_domain": r.get("primary_domain"),
            "secondary_domain": r.get("secondary_domain"),
            "competencies": r.get("competencies", [])[:5],
            "works_count": r.get("works_count", 0),
            "cited_by_count": r.get("cited_by_count", 0),
            "h_index": r.get("h_index", 0),
            "publications_count": len(pubs),
            "abstracts_count": sum(1 for p in pubs if p.get("abstract")),
        })

    if sort_by == "h_index":
        filtered.sort(key=lambda x: (x["h_index"], x["cited_by_count"]), reverse=True)
    elif sort_by == "works":
        filtered.sort(key=lambda x: (x["works_count"], x["cited_by_count"]), reverse=True)
    elif sort_by == "name":
        filtered.sort(key=lambda x: x["name"].lower())
    else:
        filtered.sort(key=lambda x: x["cited_by_count"], reverse=True)

    return {"total": len(filtered), "results": filtered}


def query_researcher_detail(author_id):
    ensure_modules()
    r = recommender.by_id.get(author_id)
    if not r:
        return None
    return _strip_embedding(r)


def query_recommendations(source_id, mode="similarity", top_k=6, different_country=True, country_filter=None, domain_filter=None):
    ensure_modules()
    if not source_id or source_id not in recommender.by_id:
        return None

    top_k = max(1, min(20, int(top_k)))
    country_filter = country_filter or None
    domain_filter = domain_filter or None

    if mode == "compare":
        sim = recommender.recommend_by_similarity(
            source_id, top_k=top_k, country_filter=country_filter,
            different_country_only=different_country, domain_filter=domain_filter
        )
        comp = recommender.recommend_by_complementarity(
            source_id, top_k=top_k, country_filter=country_filter,
            different_country_only=different_country, domain_filter=domain_filter
        )
        for item in sim:
            item["researcher"].pop("embedding", None)
        for item in comp:
            item["researcher"].pop("embedding", None)
        return {
            "source_id": source_id,
            "mode": "compare",
            "similarity": sim,
            "complementarity": comp,
        }

    if mode == "complementarity":
        recs = recommender.recommend_by_complementarity(
            source_id, top_k=top_k, country_filter=country_filter,
            different_country_only=different_country, domain_filter=domain_filter
        )
    else:
        recs = recommender.recommend_by_similarity(
            source_id, top_k=top_k, country_filter=country_filter,
            different_country_only=different_country, domain_filter=domain_filter
        )

    for item in recs:
        item["researcher"].pop("embedding", None)

    return {
        "source_id": source_id,
        "mode": mode,
        "count": len(recs),
        "results": recs,
    }


def query_explain(source_id, target_id, mode="complementarity", use_llm=True):
    ensure_modules()
    return explainer.explain_recommendation(source_id, target_id, rec_type=mode, use_llm=use_llm)


def query_proposal(researcher_ids, focus_topic="", use_llm=True):
    ensure_modules()
    return proposal_gen.generate_proposal(researcher_ids, focus_topic=focus_topic, use_llm=use_llm)


def query_profile_enhance(author_id):
    """STEP 2 (LLM Profiling): Synthesizes an executive research portrait from OpenAlex abstracts."""
    ensure_modules()
    r = recommender.by_id.get(author_id)
    if not r:
        return {"error": "Researcher not found"}

    pubs = r.get("publications", [])[:4]
    pub_blocks = []
    for i, p in enumerate(pubs, 1):
        ab = (p.get("abstract") or "").strip()[:360]
        pub_blocks.append(f"[{i}] \"{p.get('title')}\" ({p.get('publication_year') or 'n.d.'}) — {ab}")

    system_prompt = (
        "You are an academic research profiler for the Weimar Research Hub (Poland, Germany, France). "
        "Using ONLY the researcher's OpenAlex metadata and publications provided, return a concise JSON object with:\n"
        '{"executive_bio": "3-sentence academic summary highlighting core problems and methods", '
        '"methodological_strengths": ["strength 1", "strength 2", "strength 3"], '
        '"ideal_collaboration_angle": "1-2 sentences describing what complementary partner profile creates highest synergy."}'
    )
    user_prompt = (
        f"Researcher: {r.get('name')} ({r.get('affiliation_full') or r.get('affiliation')}, {r.get('country')})\n"
        f"Domain: {r.get('primary_domain')} | Field: {r.get('field')} | Subfield: {r.get('subfield')}\n"
        f"Competencies: {', '.join((r.get('competencies') or [])[:8])}\n"
        f"Metrics: {r.get('works_count')} works, {r.get('cited_by_count')} citations, h-index {r.get('h_index')}\n"
        f"Publications:\n" + ("\n".join(pub_blocks) if pub_blocks else "No abstracts available.")
    )

    res = llm_client.generate(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.3,
        max_tokens=420,
        expect_json=True,
    )
    if not res.get("ok"):
        return {
            "ok": False,
            "used_llm": False,
            "error": res.get("error") or "No LLM configured. Open LLM Setup in the top bar to connect Groq, Gemini, OpenRouter, or Ollama.",
        }

    parsed = res.get("json") or {}
    return {
        "ok": True,
        "used_llm": True,
        "provider": res.get("provider_label"),
        "model": res.get("model"),
        "latency_ms": res.get("latency_ms"),
        "executive_bio": parsed.get("executive_bio") or res.get("text"),
        "methodological_strengths": parsed.get("methodological_strengths") or [],
        "ideal_collaboration_angle": parsed.get("ideal_collaboration_angle") or "",
    }


def query_llm_status():
    return llm_client.get_status()


def query_llm_config(data):
    if data.get("clear_provider"):
        return llm_client.clear_provider_key(data["clear_provider"])
    return llm_client.update_config(
        provider=data.get("provider", "auto"),
        api_key=data.get("api_key"),
        model=data.get("model", ""),
        ollama_url=data.get("ollama_url", "http://localhost:11434"),
    )


def query_llm_test(data):
    return llm_client.test_connection(
        provider=data.get("provider") or None,
        api_key=data.get("api_key") or None,
        model=data.get("model") or None,
        ollama_url=data.get("ollama_url") or None,
    )


def query_auto_consortium(anchor_id=None):
    """Builds a high-synergy trilateral PL–DE–FR consortium anchored on anchor_id or diverse leaders."""
    ensure_modules()
    if anchor_id and anchor_id in recommender.by_id:
        anchor = recommender.by_id[anchor_id]
        anchor_country = anchor.get("country")
        other_countries = [c for c in ("PL", "DE", "FR") if c != anchor_country]
        picked = [_strip_embedding(anchor)]
        used_domains = {anchor.get("primary_domain")}
        for c in other_countries:
            recs = recommender.recommend_by_complementarity(anchor_id, top_k=120, country_filter=c)
            chosen = next(
                (item["researcher"] for item in recs if item["researcher"].get("primary_domain") not in used_domains),
                recs[0]["researcher"] if recs else None
            )
            if chosen:
                chosen_clean = _strip_embedding(chosen)
                picked.append(chosen_clean)
                used_domains.add(chosen_clean.get("primary_domain"))
        return {"consortium": picked}

    picked = []
    used_domains = set()
    for c in ("PL", "DE", "FR"):
        pool = [r for r in recommender.researchers if r.get("country") == c and r.get("primary_domain") not in used_domains]
        if not pool:
            pool = [r for r in recommender.researchers if r.get("country") == c]
        pool.sort(key=lambda x: x.get("cited_by_count", 0), reverse=True)
        top_slice = pool[:min(35, len(pool))]
        if top_slice:
            chosen = random.choice(top_slice)
            picked.append(_strip_embedding(chosen))
            used_domains.add(chosen.get("primary_domain"))
    return {"consortium": picked}


def query_stats():
    ensure_modules()
    total = len(recommender.researchers)
    country_counts = Counter(r.get("country") for r in recommender.researchers)
    domain_counts = Counter(r.get("primary_domain") for r in recommender.researchers)
    field_counts = Counter(r.get("field") for r in recommender.researchers if r.get("field"))

    inst_map = {}
    for r in recommender.researchers:
        key = (r.get("country"), r.get("affiliation"))
        if key not in inst_map:
            inst_map[key] = {
                "country": r.get("country"),
                "short_name": r.get("affiliation"),
                "full_name": r.get("affiliation_full") or r.get("affiliation"),
                "city": r.get("city") or "",
                "count": 0
            }
        inst_map[key]["count"] += 1

    institutions_list = sorted(inst_map.values(), key=lambda x: (x["country"], -x["count"]))
    total_pubs = sum(len(r.get("publications", [])) for r in recommender.researchers)
    total_abstracts = sum(
        sum(1 for p in r.get("publications", []) if p.get("abstract"))
        for r in recommender.researchers
    )
    orcid_count = sum(1 for r in recommender.researchers if r.get("orcid"))
    coauthors_count = sum(1 for r in recommender.researchers if r.get("coauthors"))

    # Spotlight researchers for instant one-click exploration
    spotlight_names = ["Radosław Klimek", "Cordelia Schmid", "Guido Kroemer", "Jack J. Dongarra", "Jost Bruno Jonas", "Philippe Ciais"]
    by_name = {r.get("name"): r for r in recommender.researchers}
    featured = []
    for nm in spotlight_names:
        if nm in by_name:
            r = by_name[nm]
            featured.append({
                "openalex_id": r["openalex_id"],
                "name": r["name"],
                "affiliation": r["affiliation"],
                "country": r["country"],
                "field": r["field"],
            })

    return {
        "total_researchers": total,
        "total_publications": total_pubs,
        "total_abstracts": total_abstracts,
        "orcid_count": orcid_count,
        "orcid_pct": round((orcid_count / max(1, total)) * 100, 1),
        "coauthors_count": coauthors_count,
        "countries": dict(country_counts),
        "institutions": institutions_list,
        "affiliations": sorted({r.get("affiliation") for r in recommender.researchers if r.get("affiliation")}),
        "domains": [{"name": k, "count": v} for k, v in domain_counts.most_common()],
        "fields": [{"name": k, "count": v} for k, v in field_counts.most_common(16)],
        "featured_researchers": featured,
    }


def query_benchmarks():
    ensure_modules()
    by_name = {r.get("name"): r.get("openalex_id") for r in recommender.researchers}
    scenarios = []
    if BENCHMARK_CSV.exists():
        with open(BENCHMARK_CSV, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                goal_en = GOAL_TRANSLATIONS.get(row["goal"], row["goal"])
                scenarios.append({
                    "id": int(row["scenario_id"]),
                    "field": row["field"],
                    "goal": goal_en,
                    "type": row["type"],
                    "source_name": row["source_name"],
                    "source_id": by_name.get(row["source_name"]),
                    "source_affil": row["source_affil"],
                    "p5": round(float(row["p5_target"]) * 100, 1),
                    "p10": round(float(row["p10_target"]) * 100, 1),
                    "map10": round(float(row["map_target"]) * 100, 1),
                    "p5_random": round(float(row["p5_rand"]) * 100, 1),
                })

    return {
        "summary": {
            "total_scenarios": len(scenarios) or 24,
            "disciplines_tested": 12,
            "similarity": {"p5": 98.3, "p10": 95.0, "map10": 98.2, "count": 12},
            "complementarity": {"p5": 78.3, "p10": 79.2, "map10": 83.6, "count": 12},
            "overall": {"p5": 88.3, "p10": 87.1, "map10": 90.9, "count": 24},
            "random_baseline": {"p5": 30.0},
            "proposal_avg_score": 4.87,
        },
        "scenarios": scenarios,
        "evaluated_proposals": EVALUATED_PROPOSALS,
    }


# Try Flask first; gracefully fall back to stdlib ThreadingHTTPServer if Flask is absent
try:
    from flask import Flask, jsonify, request, send_from_directory
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False

if HAS_FLASK:
    app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")

    @app.route("/")
    def index():
        return send_from_directory(str(FRONTEND_DIR), "index.html")

    @app.route("/api/researchers", methods=["GET"])
    def api_researchers():
        return jsonify(query_researchers(
            country=request.args.get("country", ""),
            affiliation=request.args.get("affiliation", ""),
            domain=request.args.get("domain", ""),
            field=request.args.get("field", ""),
            sort_by=request.args.get("sort", "cited"),
            q=request.args.get("q", ""),
            min_h=request.args.get("min_h", 0),
        ))

    @app.route("/api/researchers/<author_id>", methods=["GET"])
    def api_researcher_detail(author_id):
        rec = query_researcher_detail(author_id)
        if not rec:
            return jsonify({"error": "Researcher not found"}), 404
        return jsonify(rec)

    @app.route("/api/recommendations", methods=["GET"])
    def api_recommendations():
        source_id = request.args.get("source_id", "")
        mode = request.args.get("mode", "similarity")
        top_k = int(request.args.get("top_k", 6))
        diff_param = request.args.get("different_country", request.args.get("foreign_only", "true"))
        different_country = diff_param.lower() == "true"
        country_filter = request.args.get("country") or None
        domain_filter = request.args.get("domain") or None

        res = query_recommendations(source_id, mode, top_k, different_country, country_filter, domain_filter)
        if res is None:
            return jsonify({"error": "Invalid source researcher ID"}), 400
        return jsonify(res)

    @app.route("/api/explain", methods=["POST"])
    def api_explain():
        data = request.get_json() or {}
        source_id = data.get("source_id")
        target_id = data.get("target_id")
        mode = data.get("mode", "complementarity")
        use_llm = bool(data.get("use_llm", True))
        if not source_id or not target_id:
            return jsonify({"error": "Both source_id and target_id are required"}), 400
        return jsonify(query_explain(source_id, target_id, mode, use_llm=use_llm))

    @app.route("/api/proposals", methods=["POST"])
    def api_proposals():
        data = request.get_json() or {}
        researcher_ids = data.get("researcher_ids", [])
        focus_topic = data.get("focus_topic", "")
        use_llm = bool(data.get("use_llm", True))
        if not (2 <= len(researcher_ids) <= 3):
            return jsonify({"error": "Please select between 2 and 3 researchers"}), 400
        return jsonify(query_proposal(researcher_ids, focus_topic, use_llm=use_llm))

    @app.route("/api/profile/enhance", methods=["POST"])
    def api_profile_enhance():
        data = request.get_json() or {}
        author_id = data.get("author_id", "")
        if not author_id:
            return jsonify({"error": "author_id is required"}), 400
        return jsonify(query_profile_enhance(author_id))

    @app.route("/api/llm/status", methods=["GET"])
    def api_llm_status():
        return jsonify(query_llm_status())

    @app.route("/api/llm/config", methods=["POST"])
    def api_llm_config():
        data = request.get_json() or {}
        return jsonify(query_llm_config(data))

    @app.route("/api/llm/test", methods=["POST"])
    def api_llm_test():
        data = request.get_json() or {}
        return jsonify(query_llm_test(data))

    @app.route("/api/auto-consortium", methods=["GET"])
    def api_auto_consortium():
        anchor_id = request.args.get("anchor_id") or None
        return jsonify(query_auto_consortium(anchor_id))

    @app.route("/api/stats", methods=["GET"])
    def api_stats():
        return jsonify(query_stats())

    @app.route("/api/benchmarks", methods=["GET"])
    def api_benchmarks():
        return jsonify(query_benchmarks())


MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
}


class FallbackHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, rel_name):
        target = (FRONTEND_DIR / rel_name).resolve()
        if not str(target).startswith(str(FRONTEND_DIR.resolve())) or not target.is_file():
            self._send_json({"error": "Not found"}, 404)
            return
        content = target.read_bytes()
        mime = MIME_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        if path == "/":
            self._send_static("index.html")
        elif path in ("/styles.css", "/app.js"):
            self._send_static(path.lstrip("/"))
        elif path == "/api/stats":
            self._send_json(query_stats())
        elif path == "/api/llm/status":
            self._send_json(query_llm_status())
        elif path == "/api/benchmarks":
            self._send_json(query_benchmarks())
        elif path == "/api/auto-consortium":
            self._send_json(query_auto_consortium(qs.get("anchor_id")))
        elif path == "/api/researchers":
            self._send_json(query_researchers(
                country=qs.get("country", ""),
                affiliation=qs.get("affiliation", ""),
                domain=qs.get("domain", ""),
                field=qs.get("field", ""),
                sort_by=qs.get("sort", "cited"),
                q=qs.get("q", ""),
                min_h=qs.get("min_h", 0),
            ))
        elif path.startswith("/api/researchers/"):
            author_id = path.split("/")[-1]
            rec = query_researcher_detail(author_id)
            if not rec:
                self._send_json({"error": "Researcher not found"}, 404)
            else:
                self._send_json(rec)
        elif path == "/api/recommendations":
            diff_val = qs.get("different_country", qs.get("foreign_only", "true")).lower() == "true"
            res = query_recommendations(
                source_id=qs.get("source_id", ""),
                mode=qs.get("mode", "similarity"),
                top_k=int(qs.get("top_k", 6)),
                different_country=diff_val,
                country_filter=qs.get("country") or None,
                domain_filter=qs.get("domain") or None,
            )
            if res is None:
                self._send_json({"error": "Invalid source researcher ID"}, 400)
            else:
                self._send_json(res)
        else:
            self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            data = {}

        if path == "/api/explain":
            source_id = data.get("source_id")
            target_id = data.get("target_id")
            mode = data.get("mode", "complementarity")
            use_llm = bool(data.get("use_llm", True))
            if not source_id or not target_id:
                self._send_json({"error": "Both source_id and target_id are required"}, 400)
            else:
                self._send_json(query_explain(source_id, target_id, mode, use_llm=use_llm))
        elif path == "/api/proposals":
            researcher_ids = data.get("researcher_ids", [])
            focus_topic = data.get("focus_topic", "")
            use_llm = bool(data.get("use_llm", True))
            if not (2 <= len(researcher_ids) <= 3):
                self._send_json({"error": "Please select between 2 and 3 researchers"}, 400)
            else:
                self._send_json(query_proposal(researcher_ids, focus_topic, use_llm=use_llm))
        elif path == "/api/profile/enhance":
            author_id = data.get("author_id", "")
            if not author_id:
                self._send_json({"error": "author_id is required"}, 400)
            else:
                self._send_json(query_profile_enhance(author_id))
        elif path == "/api/llm/config":
            self._send_json(query_llm_config(data))
        elif path == "/api/llm/test":
            self._send_json(query_llm_test(data))
        else:
            self._send_json({"error": "Not found"}, 404)

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    ensure_modules()
    status = query_llm_status()
    port = int(os.environ.get("PORT", 5000))
    print("=" * 72)
    print(f"Weimar Research Hub running at: http://localhost:{port}")
    if status["enabled"]:
        print(f"Active LLM: {status['active_provider_label']} ({status['active_model']})")
    else:
        print("Active LLM: None (Deterministic Fallback — click 'LLM Setup' in the top bar to connect Groq/Gemini/Ollama)")
    print("=" * 72)
    if HAS_FLASK:
        app.run(host="0.0.0.0", port=port, debug=False)
    else:
        server = ThreadingHTTPServer(("0.0.0.0", port), FallbackHandler)
        server.serve_forever()
