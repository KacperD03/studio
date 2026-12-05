"""
Weimar Research Hub — Self-Contained Full Web Application Server
Runs completely standalone from inside this folder with zero external dependencies required
(uses Flask if installed, or automatically falls back to Python's ThreadingHTTPServer).

Launch:
    python app.py
Open in browser: http://localhost:5050
"""

import json
import os
import random
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from krok2_profilowanie_i_rekomendacje import (
    BENCHMARK_SCENARIOS,
    EVALUATED_PROPOSALS,
    WeimarCoreEngine,
)

CURRENT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = CURRENT_DIR / "frontend"

engine = WeimarCoreEngine()


def query_stats():
    total = len(engine.researchers)
    country_counts = Counter(r.get("country") for r in engine.researchers)
    domain_counts = Counter(r.get("primary_domain") for r in engine.researchers)
    field_counts = Counter(r.get("field") for r in engine.researchers if r.get("field"))

    inst_map = {}
    for r in engine.researchers:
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
    total_pubs = sum(len(r.get("publications", [])) for r in engine.researchers)
    total_abstracts = sum(
        sum(1 for p in r.get("publications", []) if p.get("abstract"))
        for r in engine.researchers
    )
    orcid_count = sum(1 for r in engine.researchers if r.get("orcid"))
    coauthors_count = sum(1 for r in engine.researchers if r.get("coauthors"))

    spotlight_names = ["Radosław Klimek", "Cordelia Schmid", "Guido Kroemer", "Jack J. Dongarra", "Jost Bruno Jonas", "Philippe Ciais"]
    by_name = {r.get("name"): r for r in engine.researchers}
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
        "affiliations": sorted({r.get("affiliation") for r in engine.researchers if r.get("affiliation")}),
        "domains": [{"name": k, "count": v} for k, v in domain_counts.most_common()],
        "fields": [{"name": k, "count": v} for k, v in field_counts.most_common(16)],
        "featured_researchers": featured,
    }


def query_researchers(country="", affiliation="", domain="", field="", sort_by="cited", q="", min_h=0):
    ql = (q or "").lower().strip()
    try:
        min_h_val = int(min_h) if min_h else 0
    except ValueError:
        min_h_val = 0

    filtered = []
    for r in engine.researchers:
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


def query_recommendations(source_id, mode="similarity", top_k=6, different_country=True, country_filter=None, domain_filter=None):
    if not source_id or source_id not in engine.by_id:
        return None
    top_k = max(1, min(20, int(top_k)))
    country_filter = country_filter or None
    domain_filter = domain_filter or None

    if mode == "compare":
        return {
            "source_id": source_id,
            "mode": "compare",
            "similarity": engine.recommend_by_similarity(
                source_id, top_k=top_k, different_country_only=different_country,
                country_filter=country_filter, domain_filter=domain_filter
            ),
            "complementarity": engine.recommend_by_complementarity(
                source_id, top_k=top_k, different_country_only=different_country,
                country_filter=country_filter, domain_filter=domain_filter
            ),
        }

    if mode == "complementarity":
        recs = engine.recommend_by_complementarity(
            source_id, top_k=top_k, different_country_only=different_country,
            country_filter=country_filter, domain_filter=domain_filter
        )
    else:
        recs = engine.recommend_by_similarity(
            source_id, top_k=top_k, different_country_only=different_country,
            country_filter=country_filter, domain_filter=domain_filter
        )
    return {"source_id": source_id, "mode": mode, "count": len(recs), "results": recs}


def query_auto_consortium(anchor_id=None):
    if anchor_id and anchor_id in engine.by_id:
        anchor = engine.by_id[anchor_id]
        anchor_country = anchor.get("country")
        other_countries = [c for c in ("PL", "DE", "FR") if c != anchor_country]
        picked = [engine.strip_embedding(anchor)]
        used_domains = {anchor.get("primary_domain")}
        for c in other_countries:
            recs = engine.recommend_by_complementarity(anchor_id, top_k=120, country_filter=c)
            chosen = next(
                (item["researcher"] for item in recs if item["researcher"].get("primary_domain") not in used_domains),
                recs[0]["researcher"] if recs else None
            )
            if chosen:
                picked.append(chosen)
                used_domains.add(chosen.get("primary_domain"))
        return {"consortium": picked}

    picked = []
    used_domains = set()
    for c in ("PL", "DE", "FR"):
        pool = [r for r in engine.researchers if r.get("country") == c and r.get("primary_domain") not in used_domains]
        if not pool:
            pool = [r for r in engine.researchers if r.get("country") == c]
        pool.sort(key=lambda x: x.get("cited_by_count", 0), reverse=True)
        top_slice = pool[:min(35, len(pool))]
        if top_slice:
            chosen = random.choice(top_slice)
            picked.append(engine.strip_embedding(chosen))
            used_domains.add(chosen.get("primary_domain"))
    return {"consortium": picked}


def query_benchmarks():
    by_name = {r.get("name"): r.get("openalex_id") for r in engine.researchers}
    scenarios = [dict(s, source_id=by_name.get(s["source_name"])) for s in BENCHMARK_SCENARIOS]
    return {
        "summary": {
            "total_scenarios": len(scenarios),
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

    @app.route("/api/stats")
    def api_stats():
        return jsonify(query_stats())

    @app.route("/api/benchmarks")
    def api_benchmarks():
        return jsonify(query_benchmarks())

    @app.route("/api/auto-consortium")
    def api_auto_consortium():
        return jsonify(query_auto_consortium(request.args.get("anchor_id")))

    @app.route("/api/researchers")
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

    @app.route("/api/researchers/<author_id>")
    def api_researcher_detail(author_id):
        r = engine.by_id.get(author_id)
        if not r:
            return jsonify({"error": "Researcher not found"}), 404
        return jsonify(engine.strip_embedding(r))

    @app.route("/api/recommendations")
    def api_recommendations():
        source_id = request.args.get("source_id", "")
        mode = request.args.get("mode", "similarity")
        top_k = int(request.args.get("top_k", 6))
        diff_param = request.args.get("different_country", request.args.get("foreign_only", "true"))
        different_country = diff_param.lower() == "true"
        res = query_recommendations(
            source_id, mode, top_k, different_country,
            request.args.get("country") or None,
            request.args.get("domain") or None,
        )
        if res is None:
            return jsonify({"error": "Invalid source researcher ID"}), 400
        return jsonify(res)

    @app.route("/api/explain", methods=["POST"])
    def api_explain():
        data = request.get_json() or {}
        if not data.get("source_id") or not data.get("target_id"):
            return jsonify({"error": "Both source_id and target_id are required"}), 400
        return jsonify(engine.explain_recommendation(data["source_id"], data["target_id"], rec_type=data.get("mode", "complementarity")))

    @app.route("/api/proposals", methods=["POST"])
    def api_proposals():
        data = request.get_json() or {}
        ids = data.get("researcher_ids", [])
        if not (2 <= len(ids) <= 3):
            return jsonify({"error": "Please select between 2 and 3 researchers"}), 400
        return jsonify(engine.generate_proposal(ids, focus_topic=data.get("focus_topic", "")))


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
            r = engine.by_id.get(author_id)
            if not r:
                self._send_json({"error": "Researcher not found"}, 404)
            else:
                self._send_json(engine.strip_embedding(r))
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
            if not data.get("source_id") or not data.get("target_id"):
                self._send_json({"error": "Both source_id and target_id are required"}, 400)
            else:
                self._send_json(engine.explain_recommendation(
                    data["source_id"], data["target_id"], rec_type=data.get("mode", "complementarity")
                ))
        elif path == "/api/proposals":
            ids = data.get("researcher_ids", [])
            if not (2 <= len(ids) <= 3):
                self._send_json({"error": "Please select between 2 and 3 researchers"}, 400)
            else:
                self._send_json(engine.generate_proposal(ids, focus_topic=data.get("focus_topic", "")))
        else:
            self._send_json({"error": "Not found"}, 404)

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    print("=" * 72)
    print(f"Weimar Research Hub (Standalone) running at: http://localhost:{port}")
    print("=" * 72)
    if HAS_FLASK:
        app.run(host="0.0.0.0", port=port, debug=False)
    else:
        server = ThreadingHTTPServer(("0.0.0.0", port), FallbackHandler)
        server.serve_forever()
