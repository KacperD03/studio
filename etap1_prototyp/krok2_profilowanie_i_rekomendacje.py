"""
Weimar Research Hub — Self-Contained Core Engine (Standalone Folder)
Includes:
1. PartnerRecommender (Topic Similarity & Skill Complementarity on 128-D embeddings)
2. RecommendationExplainer (RAG publication retrieval + evidence-grounded rationale)
3. ProposalGenerator (2–3 researcher consortium grant proposal with WP1–WP4 & timeline)
4. 24-scenario Evaluation Benchmarks dataset

Runs cleanly with NumPy when available, or seamlessly in pure Python (zero pip installs).
"""

import json
import math
import os
import re
from pathlib import Path

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

CURRENT_DIR = Path(__file__).resolve().parent
DATA_FILE = CURRENT_DIR / "dane_naukowcy.json"

INTERDISCIPLINARY_SYNERGY = {
    ("Computer Science & AI", "Medicine & Health Sciences"): 0.96,
    ("Computer Science & AI", "Biology, Genetics & Biotechnology"): 0.95,
    ("Computer Science & AI", "Engineering, Energy & Robotics"): 0.94,
    ("Computer Science & AI", "Physics, Astronomy & Quantum Tech"): 0.92,
    ("Computer Science & AI", "Earth, Climate & Environmental Science"): 0.91,
    ("Computer Science & AI", "Social Sciences, Economics & Psychology"): 0.89,
    ("Computer Science & AI", "Mathematics & Statistics"): 0.91,
    ("Computer Science & AI", "Chemistry & Materials Science"): 0.88,
    ("Medicine & Health Sciences", "Biology, Genetics & Biotechnology"): 0.96,
    ("Medicine & Health Sciences", "Chemistry & Materials Science"): 0.92,
    ("Medicine & Health Sciences", "Engineering, Energy & Robotics"): 0.90,
    ("Medicine & Health Sciences", "Social Sciences, Economics & Psychology"): 0.87,
    ("Medicine & Health Sciences", "Mathematics & Statistics"): 0.88,
    ("Biology, Genetics & Biotechnology", "Chemistry & Materials Science"): 0.93,
    ("Biology, Genetics & Biotechnology", "Earth, Climate & Environmental Science"): 0.93,
    ("Biology, Genetics & Biotechnology", "Physics, Astronomy & Quantum Tech"): 0.86,
    ("Physics, Astronomy & Quantum Tech", "Chemistry & Materials Science"): 0.95,
    ("Physics, Astronomy & Quantum Tech", "Engineering, Energy & Robotics"): 0.94,
    ("Physics, Astronomy & Quantum Tech", "Mathematics & Statistics"): 0.94,
    ("Chemistry & Materials Science", "Engineering, Energy & Robotics"): 0.95,
    ("Chemistry & Materials Science", "Earth, Climate & Environmental Science"): 0.91,
    ("Engineering, Energy & Robotics", "Earth, Climate & Environmental Science"): 0.95,
    ("Engineering, Energy & Robotics", "Mathematics & Statistics"): 0.89,
    ("Engineering, Energy & Robotics", "Social Sciences, Economics & Psychology"): 0.85,
    ("Earth, Climate & Environmental Science", "Social Sciences, Economics & Psychology"): 0.93,
    ("Mathematics & Statistics", "Social Sciences, Economics & Psychology"): 0.90,
}

DOMAIN_META = {
    "Computer Science & AI": ("AI", "Artificial Intelligence & Computational Modeling"),
    "Medicine & Health Sciences": ("MED", "Clinical Diagnostics & Translational Medicine"),
    "Biology, Genetics & Biotechnology": ("BIO", "Molecular Biology & Biotechnology"),
    "Physics, Astronomy & Quantum Tech": ("PHYS", "Applied Physics & Quantum Technologies"),
    "Chemistry & Materials Science": ("MAT", "Functional Materials & Chemical Engineering"),
    "Engineering, Energy & Robotics": ("ENG", "Intelligent Systems & Clean Energy Engineering"),
    "Mathematics & Statistics": ("MATH", "Mathematical Modeling & Stochastic Analysis"),
    "Earth, Climate & Environmental Science": ("ECO", "Climate Intelligence & Environmental Resilience"),
    "Social Sciences, Economics & Psychology": ("SOC", "Socio-Economic Policy & Innovation Analytics"),
}

RAG_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "been", "being", "their", "which", "such", "also", "more",
    "most", "can", "may", "will", "into", "over", "under", "between", "among",
    "through", "using", "used", "based", "study", "studies", "paper", "results",
    "result", "method", "methods", "approach", "approaches", "model", "models",
    "analysis", "system", "systems", "data", "high", "low", "new", "novel",
    "large", "small", "different", "various", "important", "significant", "show",
    "shown", "present", "presented", "proposed", "propose", "however", "while",
    "both", "two", "three", "one", "well", "these", "those", "than", "then",
    "when", "where", "who", "whom", "what", "how", "all", "each", "other",
    "only", "some", "many", "several", "first", "second", "work", "research",
    "science", "scientific", "article", "review", "state", "effect", "effects",
    "performance", "properties", "application", "applications", "during", "about",
    "after", "before", "within", "without", "across", "potential",
    "abstract", "introduction", "background", "conclusion", "conclusions",
    "purpose", "objective", "objectives", "summary", "advanced", "conditions",
    "focus", "level", "aspects", "role", "current", "recent"
}

BENCHMARK_SCENARIOS = [
    {"id": 1, "field": "Computer Science", "goal": "AI & Algorithms (PL)", "type": "similarity", "source_name": "Jack J. Dongarra", "source_affil": "AGH (PL)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 0.0},
    {"id": 2, "field": "Computer Science", "goal": "AI + Medicine / Physics (DE)", "type": "complementarity", "source_name": "Cordelia Schmid", "source_affil": "TUM (DE)", "p5": 100.0, "p10": 90.0, "map10": 98.9, "p5_random": 80.0},
    {"id": 3, "field": "Medicine", "goal": "Clinical Medicine (DE)", "type": "similarity", "source_name": "Jost Bruno Jonas", "source_affil": "Heidelberg (DE)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 0.0},
    {"id": 4, "field": "Medicine", "goal": "Medicine + Neurobiology / AI (FR)", "type": "complementarity", "source_name": "Kaj Blennow", "source_affil": "Sorbonne (FR)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 40.0},
    {"id": 5, "field": "Biochemistry, Genetics and Molecular Biology", "goal": "Molecular Biology & Genetics (FR)", "type": "similarity", "source_name": "Guido Kroemer", "source_affil": "Sorbonne (FR)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 20.0},
    {"id": 6, "field": "Biochemistry, Genetics and Molecular Biology", "goal": "Biotechnology + Medicine / Chemistry (PL)", "type": "complementarity", "source_name": "Stefano Volinia", "source_affil": "UW (PL)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 60.0},
    {"id": 7, "field": "Physics and Astronomy", "goal": "Quantum & Particle Physics (PL)", "type": "similarity", "source_name": "Z. Doležal", "source_affil": "AGH (PL)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 0.0},
    {"id": 8, "field": "Physics and Astronomy", "goal": "Physics + Materials / Computer Science (FR)", "type": "complementarity", "source_name": "Y. Wu", "source_affil": "Paris-Saclay (FR)", "p5": 60.0, "p10": 80.0, "map10": 68.4, "p5_random": 40.0},
    {"id": 9, "field": "Chemistry", "goal": "Applied Chemistry & Catalysis (DE)", "type": "similarity", "source_name": "Horst Kessler", "source_affil": "TUM (DE)", "p5": 100.0, "p10": 90.0, "map10": 98.9, "p5_random": 0.0},
    {"id": 10, "field": "Chemistry", "goal": "Chemistry + Materials / Environmental Science (PL)", "type": "complementarity", "source_name": "Tomislav Friščić", "source_affil": "UW (PL)", "p5": 80.0, "p10": 90.0, "map10": 90.6, "p5_random": 100.0},
    {"id": 11, "field": "Materials Science", "goal": "Nanomaterials & Composites (FR)", "type": "similarity", "source_name": "Patrick Couvreur", "source_affil": "Paris-Saclay (FR)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 0.0},
    {"id": 12, "field": "Materials Science", "goal": "Materials + Physics / Engineering (DE)", "type": "complementarity", "source_name": "Tao Zhang", "source_affil": "TUM (DE)", "p5": 80.0, "p10": 60.0, "map10": 86.3, "p5_random": 60.0},
    {"id": 13, "field": "Engineering", "goal": "Engineering & Diagnostics (PL)", "type": "similarity", "source_name": "Rui Luís Reis", "source_affil": "AGH (PL)", "p5": 80.0, "p10": 80.0, "map10": 88.0, "p5_random": 0.0},
    {"id": 14, "field": "Engineering", "goal": "Engineering + AI / Materials / Energy (DE)", "type": "complementarity", "source_name": "Hubert Andreas Gasteiger", "source_affil": "TUM (DE)", "p5": 80.0, "p10": 70.0, "map10": 86.9, "p5_random": 80.0},
    {"id": 15, "field": "Mathematics", "goal": "Applied Mathematics & Analysis (FR)", "type": "similarity", "source_name": "Ronald R. Coifman", "source_affil": "Paris-Saclay (FR)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 0.0},
    {"id": 16, "field": "Mathematics", "goal": "Mathematics + Computer Science / Economics (PL)", "type": "complementarity", "source_name": "Noga Alon", "source_affil": "PW (PL)", "p5": 80.0, "p10": 90.0, "map10": 78.6, "p5_random": 40.0},
    {"id": 17, "field": "Environmental Science", "goal": "Environmental Science & Climate (DE)", "type": "similarity", "source_name": "Dieter Gerten", "source_affil": "Humboldt (DE)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 0.0},
    {"id": 18, "field": "Environmental Science", "goal": "Environment + Economics / Biology (FR)", "type": "complementarity", "source_name": "Philippe Ciais", "source_affil": "Paris-Saclay (FR)", "p5": 60.0, "p10": 60.0, "map10": 62.6, "p5_random": 40.0},
    {"id": 19, "field": "Neuroscience", "goal": "Cognitive Neuroscience (DE)", "type": "similarity", "source_name": "Christof Koch", "source_affil": "Humboldt (DE)", "p5": 100.0, "p10": 100.0, "map10": 100.0, "p5_random": 20.0},
    {"id": 20, "field": "Neuroscience", "goal": "Neuroscience + AI / Medicine (PL)", "type": "complementarity", "source_name": "Andrzej S Cichocki", "source_affil": "PW (PL)", "p5": 100.0, "p10": 80.0, "map10": 95.9, "p5_random": 60.0},
    {"id": 21, "field": "Social Sciences", "goal": "Social Sciences & Public Policy (FR)", "type": "similarity", "source_name": "Jaime A. Teixeira da Silva", "source_affil": "Sorbonne (FR)", "p5": 100.0, "p10": 80.0, "map10": 95.3, "p5_random": 0.0},
    {"id": 22, "field": "Social Sciences", "goal": "Social Sciences + AI / Environment (PL)", "type": "complementarity", "source_name": "Oded Stark", "source_affil": "UW (PL)", "p5": 20.0, "p10": 40.0, "map10": 56.5, "p5_random": 20.0},
    {"id": 23, "field": "Economics, Econometrics and Finance", "goal": "Economics & Econometrics (DE)", "type": "similarity", "source_name": "Simiao Chen", "source_affil": "Heidelberg (DE)", "p5": 100.0, "p10": 90.0, "map10": 96.3, "p5_random": 20.0},
    {"id": 24, "field": "Economics, Econometrics and Finance", "goal": "Economics + Mathematics / Computer Science (FR)", "type": "complementarity", "source_name": "Jean Jacod", "source_affil": "Sorbonne (FR)", "p5": 80.0, "p10": 90.0, "map10": 78.6, "p5_random": 40.0},
]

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


def jaccard_similarity(list1, list2):
    s1 = {x.lower() for x in list1}
    s2 = {x.lower() for x in list2}
    if not s1 or not s2:
        return 0.0
    return len(s1 & s2) / len(s1 | s2)


def get_domain_synergy(domain_a, domain_b, field_a=None, field_b=None):
    if not domain_a or not domain_b:
        return 0.50
    if field_a and field_b and field_a == field_b:
        return 0.20
    if domain_a == domain_b:
        return 0.60 if (field_a != field_b) else 0.15
    return INTERDISCIPLINARY_SYNERGY.get(
        (domain_a, domain_b),
        INTERDISCIPLINARY_SYNERGY.get((domain_b, domain_a), 0.78)
    )


def shorten_skill(skill):
    if not skill:
        return "specialized research methods"
    words = skill.split()
    return " ".join(words[:4]) if len(words) > 4 else skill


def _extract_terms(pub):
    text = " ".join([
        pub.get("title") or "",
        pub.get("abstract") or "",
        " ".join(pub.get("topics") or [])
    ]).lower()
    words = re.findall(r"\b[a-z]{4,}\b", text)
    return {w for w in words if w not in RAG_STOPWORDS}


class WeimarCoreEngine:
    """Self-contained recommendation, RAG explainability & proposal engine."""

    def __init__(self, data_file=DATA_FILE):
        with open(data_file, "r", encoding="utf-8") as f:
            self.researchers = json.load(f)

        self.by_id = {r["openalex_id"]: r for r in self.researchers}
        self.id_to_idx = {r["openalex_id"]: i for i, r in enumerate(self.researchers)}

        dim = len(self.researchers[0].get("embedding", [])) if self.researchers else 0
        if HAS_NUMPY and dim > 0:
            mat = np.array([r.get("embedding", [0.0] * dim) for r in self.researchers], dtype=np.float64)
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            norms[norms < 1e-9] = 1.0
            self.emb_matrix = mat / norms
        else:
            self.emb_matrix = None

    @staticmethod
    def strip_embedding(record):
        copy = dict(record)
        copy.pop("embedding", None)
        return copy

    def _get_cosines(self, source_id):
        if self.emb_matrix is not None:
            src_vec = self.emb_matrix[self.id_to_idx[source_id]]
            return self.emb_matrix @ src_vec
        src_emb = self.by_id[source_id].get("embedding", [])
        return [sum(a * b for a, b in zip(src_emb, r.get("embedding", []))) for r in self.researchers]

    def recommend_by_similarity(self, source_id, top_k=6, different_country_only=True, country_filter=None, domain_filter=None):
        source = self.by_id.get(source_id)
        if not source:
            return []
        cosines = self._get_cosines(source_id)
        results = []

        for idx, cand in enumerate(self.researchers):
            if cand["openalex_id"] == source_id:
                continue
            if different_country_only and cand.get("country") == source.get("country"):
                continue
            if country_filter and cand.get("country") != country_filter:
                continue
            if domain_filter and cand.get("primary_domain") != domain_filter:
                continue

            cos_sim = max(0.0, min(1.0, float(cosines[idx])))
            jac_topics = jaccard_similarity(source.get("topics", []), cand.get("topics", []))
            jac_comps = jaccard_similarity(source.get("competencies", []), cand.get("competencies", []))
            same_field = 1.0 if cand.get("field") == source.get("field") else (
                0.5 if cand.get("primary_domain") == source.get("primary_domain") else 0.0
            )

            score = max(0.0, min(1.0, 0.60 * cos_sim + 0.15 * jac_topics + 0.10 * jac_comps + 0.15 * same_field))
            shared_topics = sorted(set(source.get("topics", [])) & set(cand.get("topics", [])))
            shared_comps = sorted(set(source.get("competencies", [])) & set(cand.get("competencies", [])))
            highlights = (shared_comps or shared_topics)[:3]

            results.append({
                "researcher": self.strip_embedding(cand),
                "score": round(score, 4),
                "metric_type": "similarity",
                "similarity_score": round(cos_sim, 4),
                "shared_topics": shared_topics[:5],
                "shared_competencies": shared_comps[:5],
                "score_breakdown": {
                    "semantic_cosine": round(cos_sim, 3),
                    "topic_jaccard": round(jac_topics, 3),
                    "competency_jaccard": round(jac_comps, 3),
                    "discipline_alignment": round(same_field, 2),
                },
                "rationale": (
                    f"Strong thematic alignment ({score*100:.1f}%) with publication vector cosine {cos_sim:.2f} "
                    f"in {cand.get('field')}. "
                    f"Shared focus: {', '.join(highlights) if highlights else 'closely related research methodology'}."
                )
            })

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def recommend_by_complementarity(self, source_id, top_k=6, different_country_only=True, country_filter=None, domain_filter=None):
        source = self.by_id.get(source_id)
        if not source:
            return []
        cosines = self._get_cosines(source_id)
        src_comps = set(source.get("competencies", []))
        results = []

        for idx, cand in enumerate(self.researchers):
            if cand["openalex_id"] == source_id:
                continue
            if different_country_only and cand.get("country") == source.get("country"):
                continue
            if country_filter and cand.get("country") != country_filter:
                continue
            if domain_filter and cand.get("primary_domain") != domain_filter:
                continue

            cos_sim = max(0.0, min(1.0, float(cosines[idx])))
            synergy = get_domain_synergy(
                source.get("primary_domain"), cand.get("primary_domain"),
                source.get("field"), cand.get("field")
            )
            bridge = math.exp(-((cos_sim - 0.30) ** 2) / (2 * (0.28 ** 2)))
            cand_comps = set(cand.get("competencies", []))
            unique_added = sorted(cand_comps - src_comps)
            common_ground = sorted(src_comps & cand_comps)
            unique_ratio = len(unique_added) / max(1, len(cand_comps))

            score = max(0.0, min(1.0, 0.50 * synergy + 0.32 * bridge + 0.18 * unique_ratio))

            results.append({
                "researcher": self.strip_embedding(cand),
                "score": round(score, 4),
                "metric_type": "complementarity",
                "synergy_weight": round(synergy, 3),
                "similarity_baseline": round(cos_sim, 3),
                "partner_unique_skills": unique_added[:5],
                "common_ground": common_ground[:3],
                "score_breakdown": {
                    "domain_synergy": round(synergy, 3),
                    "methodological_bridge": round(bridge, 3),
                    "novel_skill_ratio": round(unique_ratio, 3),
                    "semantic_cosine": round(cos_sim, 3),
                },
                "rationale": (
                    f"High interdisciplinary synergy ({score*100:.1f}%): [{source.get('field')}] + [{cand.get('field')}]. "
                    f"Partner contributes complementary expertise in {', '.join(unique_added[:3]) if unique_added else 'adjacent research methods'}."
                )
            })

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def explain_recommendation(self, source_id, target_id, rec_type="complementarity"):
        source = self.by_id.get(source_id)
        target = self.by_id.get(target_id)
        if not source or not target:
            return {"error": "One or both researchers could not be found."}

        invalid = {"Brak tytułu", "Bez tytułu", "Untitled publication", ""}
        pubs_a = [p for p in source.get("publications", []) if (p.get("title") or "").strip() not in invalid]
        pubs_b = [p for p in target.get("publications", []) if (p.get("title") or "").strip() not in invalid]
        if not pubs_a:
            pubs_a = [{"title": "Recent research portfolio", "publication_year": 2024, "abstract": "", "topics": []}]
        if not pubs_b:
            pubs_b = [{"title": "Recent research portfolio", "publication_year": 2024, "abstract": "", "topics": []}]

        best = None
        best_score = -1
        for pa in pubs_a:
            ta = _extract_terms(pa)
            top_a = {t.lower() for t in (pa.get("topics") or [])}
            for pb in pubs_b:
                tb = _extract_terms(pb)
                top_b = {t.lower() for t in (pb.get("topics") or [])}
                common_w = sorted(ta & tb)
                common_t = top_a & top_b
                sc = len(common_w) + 3 * len(common_t) + (1 if pa.get("abstract") and pb.get("abstract") else 0)
                if sc > best_score:
                    best_score = sc
                    best = (pa, pb, common_w[:6])

        pub_a, pub_b, keywords = best
        title_a = pub_a.get("title", "Baseline publication")
        year_a = pub_a.get("publication_year") or "n.d."
        abs_a = re.sub(r"^abstract[\s:.\-]+", "", (pub_a.get("abstract") or "").strip(), flags=re.IGNORECASE)[:220].strip()

        title_b = pub_b.get("title", "Partner publication")
        year_b = pub_b.get("publication_year") or "n.d."
        abs_b = re.sub(r"^abstract[\s:.\-]+", "", (pub_b.get("abstract") or "").strip(), flags=re.IGNORECASE)[:220].strip()

        name_a, name_b = source.get("name"), target.get("name")
        affil_a = f"{source.get('affiliation')} ({source.get('country')})"
        affil_b = f"{target.get('affiliation')} ({target.get('country')})"
        field_a, field_b = source.get("field"), target.get("field")
        domain_a, domain_b = source.get("primary_domain"), target.get("primary_domain")

        kw_str = ", ".join(keywords[:5]) if keywords else "convergent quantitative and analytical methodology"
        comps_a = set(source.get("competencies") or [])
        comps_b = set(target.get("competencies") or [])
        unique_b = sorted(comps_b - comps_a)[:4]
        shared_comps = sorted(comps_a & comps_b)[:4]

        if rec_type == "similarity":
            mode_title = "Shared Research Front (Topic Similarity)"
            rationale_text = (
                f"Collaboration between {name_a} ({affil_a}) and {name_b} ({affil_b}) builds on strong thematic "
                f"convergence within {field_a} ({domain_a}).\n\n"
                f"Publication Evidence:\n"
                f"• {name_a} examines {kw_str} in \"{title_a}\" ({year_a}).\n"
                f"• {name_b} advances closely aligned methods and experimental designs in \"{title_b}\" ({year_b}).\n\n"
                f"Strategic Value: Shared technical vocabulary accelerates joint Q1 journal manuscripts, "
                f"cross-institutional benchmark sharing, and co-supervised doctoral exchanges."
            )
        else:
            mode_title = "Interdisciplinary Synergy (Skill Complementarity)"
            added_str = ", ".join(unique_b[:3]) if unique_b else f"{field_b} methodology"
            rationale_text = (
                f"Pairing {name_a} ({affil_a}, {field_a}) with {name_b} ({affil_b}, {field_b}) forms a high-leverage "
                f"interdisciplinary alliance bridging [{domain_a}] and [{domain_b}].\n\n"
                f"Publication Evidence:\n"
                f"• {name_a} contributes domain methodology from \"{title_a}\" ({year_a}).\n"
                f"• {name_b} brings complementary expertise in {added_str}, demonstrated in \"{title_b}\" ({year_b}).\n"
                f"• Shared conceptual bridge: {kw_str}.\n\n"
                f"Strategic Value: Combining distinct methodological toolkits strengthens competitiveness for "
                f"Horizon Europe (ERC Synergy / Pillar II) and trilateral NCN–DFG–ANR Weimar Triangle grants."
            )

        return {
            "mode": mode_title,
            "engine": "Deterministic RAG Evidence Synthesis",
            "researcher_a": {
                "id": source_id, "name": name_a, "affiliation": affil_a, "field": field_a, "domain": domain_a,
                "cited_publication": {"title": title_a, "year": year_a, "doi": pub_a.get("doi"), "abstract_excerpt": (abs_a + "...") if abs_a else ""}
            },
            "researcher_b": {
                "id": target_id, "name": name_b, "affiliation": affil_b, "field": field_b, "domain": domain_b,
                "cited_publication": {"title": title_b, "year": year_b, "doi": pub_b.get("doi"), "abstract_excerpt": (abs_b + "...") if abs_b else ""}
            },
            "shared_keywords": keywords,
            "shared_competencies": shared_comps,
            "complementary_skills": unique_b,
            "recommended_grants": [
                "Horizon Europe — Pillar II Collaborative Research",
                "NCN – DFG – ANR Weimar Triangle Joint Call",
                "ERC Synergy Grant"
            ],
            "detailed_explanation": rationale_text,
        }

    def generate_proposal(self, researcher_ids, focus_topic=""):
        if not (2 <= len(researcher_ids) <= 3):
            return {"error": "Please select exactly 2 or 3 researchers."}
        selected = [self.by_id.get(rid) for rid in researcher_ids if self.by_id.get(rid)]
        if len(selected) != len(researcher_ids):
            return {"error": "One or more selected researchers could not be found."}

        focus_topic = (focus_topic or "").strip()
        affils = [f"{r.get('affiliation')} ({r.get('country')})" for r in selected]
        countries = sorted(list({r.get("country") for r in selected if r.get("country")}))
        is_weimar_triangle = set(countries) == {"PL", "DE", "FR"}
        domains = [r.get("primary_domain", "Multidisciplinary Science") for r in selected]
        fields = [r.get("field", "Research") for r in selected]

        codes, phrases = [], []
        for dom in domains:
            code, phrase = DOMAIN_META.get(dom, ("SCI", "Interdisciplinary Research"))
            if code not in codes:
                codes.append(code)
            if phrase not in phrases:
                phrases.append(phrase)

        focus_skills = [shorten_skill((r.get("competencies") or [r.get("field", "Research")])[0]) for r in selected]
        acronym = f"WEIMAR-{'-'.join(codes[:3])}"

        if focus_topic:
            project_title = f"{focus_topic}: Cross-Disciplinary Framework Integrating {phrases[0]} with {phrases[-1] if len(phrases) > 1 else focus_skills[-1]}"
        elif len(phrases) == 1:
            project_title = f"European Collaborative Platform for {phrases[0]}: Synergizing {focus_skills[0]} and {focus_skills[1]}"
        elif len(phrases) == 2:
            project_title = f"Interdisciplinary Integration of {phrases[0]} and {phrases[1]} Enabled by {focus_skills[0]}"
        else:
            project_title = f"Trilateral Research Initiative Bridging {phrases[0]}, {phrases[1]}, and {phrases[2]}"

        unique_fields = ", ".join(dict.fromkeys(fields))
        focus_sentence = f' Specifically aligned with the priority theme "{focus_topic}", the consortium targets measurable scientific and translational impact.' if focus_topic else ""
        rationale = (
            f"This initiative unites complementary research groups from {', '.join(affils)} to tackle "
            f"complex scientific challenges spanning {unique_fields}. Combining proven methodological assets "
            f"({'; '.join(focus_skills)}) enables a seamless transition from theoretical foundations to "
            f"cross-institutional validation at the European scale.{focus_sentence}"
        )

        work_packages = []
        competency_division = {}
        invalid = {"Brak tytułu", "Bez tytułu", "Untitled publication", ""}

        for idx, r in enumerate(selected, 1):
            r_name, r_affil = r.get("name"), r.get("affiliation")
            r_field, r_domain = r.get("field", r.get("primary_domain")), r.get("primary_domain")
            r_skills = [shorten_skill(s) for s in (r.get("competencies") or [])[:4]]
            r_pubs = [p.get("title") for p in r.get("publications", []) if (p.get("title") or "").strip() not in invalid][:1]
            pub_ref = f'"{r_pubs[0]}"' if r_pubs else "the group's prior peer-reviewed portfolio"

            tasks = [
                f"Design and deliver the core research module covering {', '.join(r_skills[:2]) if r_skills else r_field}.",
                f"Extend foundational methodology established in {pub_ref}.",
                f"Host bilateral doctoral visits and conduct local verification at {r_affil}."
            ]
            competency_division[r_name] = {
                "role_title": f"Work Package WP{idx} Leader",
                "affiliation": f"{r_affil} ({r.get('country')})",
                "domain": f"{r_field} ({r_domain})",
                "contributed_competencies": r_skills,
                "reference_publication": r_pubs[0] if r_pubs else None,
                "key_tasks": tasks
            }
            work_packages.append({
                "wp_id": f"WP{idx}",
                "title": f"Specialized Research Stream: {r_field}",
                "leader": f"{r_name} ({r_affil}, {r.get('country')})",
                "duration": f"M1–M{24 if idx == 1 else 28}",
                "deliverable": f"D{idx}.1 — Validated {r_field} methodology, open dataset, and technical report",
                "tasks": tasks
            })

        work_packages.append({
            "wp_id": f"WP{len(selected) + 1}",
            "title": "Cross-Disciplinary Integration, Joint Validation & Grant Dissemination",
            "leader": "Full Consortium (" + " – ".join(countries) + ")",
            "duration": "M18–M36",
            "deliverable": f"D{len(selected) + 1}.1 — Integrated benchmark suite, Q1 co-publications & Horizon Europe submission",
            "tasks": [
                "Synthesize computational, theoretical, and experimental components into a unified framework.",
                "Execute joint validation across multi-institutional datasets and benchmark scenarios.",
                "Co-author high-impact Q1 publications and prepare follow-on Horizon Europe / NCN–DFG–ANR proposals."
            ]
        })

        funding_programs = [
            "Horizon Europe — Pillar II Collaborative Research",
            "NCN – DFG – ANR Trilateral Weimar Triangle Scheme" if is_weimar_triangle else "Bilateral NCN / DFG / ANR Joint Research Call",
            "ERC Synergy Grant"
        ]

        return {
            "project_title": project_title,
            "acronym": acronym,
            "focus_topic": focus_topic or None,
            "generation_engine": "Structured Semantic Synthesis",
            "is_weimar_triangle": is_weimar_triangle,
            "countries_covered": countries,
            "duration_months": 36,
            "estimated_budget_eur": "€1.2M – €1.8M" if len(selected) == 3 else "€750K – €1.1M",
            "funding_programs": funding_programs,
            "consortium": [
                {
                    "id": r.get("openalex_id"),
                    "name": r.get("name"),
                    "affiliation": r.get("affiliation"),
                    "affiliation_full": r.get("affiliation_full") or r.get("affiliation"),
                    "country": r.get("country"),
                    "field": r.get("field"),
                    "domain": r.get("primary_domain"),
                    "h_index": r.get("h_index", 0)
                }
                for r in selected
            ],
            "scientific_rationale": rationale,
            "competency_division": competency_division,
            "work_packages": work_packages,
            "timeline_milestones": [
                {"phase": "Year 1 (M1–M12)", "title": "Foundation & Data Alignment", "details": "Kick-off workshop, shared data protocols, baseline replication, and initial doctoral mobility."},
                {"phase": "Year 2 (M13–M24)", "title": "Core Methodological Synergy", "details": "Cross-WP technical integration, intermediate benchmark validation, and first joint conference papers."},
                {"phase": "Year 3 (M25–M36)", "title": "Validation, Open Science & Scaling", "details": "Full-scale validation, open-source artifact release, Q1 journal submissions, and follow-on ERC/Horizon application."},
            ],
            "expected_outcomes": {
                "publications": [
                    f"3–4 joint Q1 peer-reviewed journal articles bridging {', '.join(dict.fromkeys(fields[:3]))}",
                    "Keynote and workshop presentations at flagship international scientific conferences"
                ],
                "software_and_artifacts": [
                    "Open-science repository containing reproducible code, computational models, and experimental protocols",
                    "Curated cross-institutional benchmark dataset with comprehensive methodological documentation"
                ],
                "grant_applications": funding_programs,
                "international_impact": (
                    "Sustainable long-term partnership across Poland, Germany, and France, including joint PhD "
                    "co-supervision (co-tutelle), early-career researcher mobility, and shared laboratory access."
                    if is_weimar_triangle else
                    f"Strengthened European research bridge across {' & '.join(countries)}, enabling joint PhD "
                    f"co-supervision and follow-on Weimar Triangle consortium expansion."
                )
            }
        }


# Backwards-compatible alias
SilnikRekomendacji = WeimarCoreEngine

if __name__ == "__main__":
    engine = WeimarCoreEngine()
    sample = next((r for r in engine.researchers if r.get("name") == "Radosław Klimek"), engine.researchers[0])
    sid = sample["openalex_id"]
    print("=" * 72)
    print("WEIMAR RESEARCH HUB — STANDALONE ENGINE SELF-TEST")
    print("=" * 72)
    print(f"Researcher: {sample['name']} ({sample['affiliation']}, {sample['country']}) — {sample['primary_domain']}")
    print("\n--- TOPIC SIMILARITY (International Top 3) ---")
    for i, rec in enumerate(engine.recommend_by_similarity(sid, top_k=3, different_country_only=True), 1):
        print(f"  {i}. [{rec['score']*100:.1f}%] {rec['researcher']['name']} ({rec['researcher']['affiliation']}, {rec['researcher']['country']})")
    print("\n--- SKILL COMPLEMENTARITY (International Top 3) ---")
    for i, rec in enumerate(engine.recommend_by_complementarity(sid, top_k=3, different_country_only=True), 1):
        print(f"  {i}. [{rec['score']*100:.1f}%] {rec['researcher']['name']} ({rec['researcher']['affiliation']}, {rec['researcher']['country']})")
    print("=" * 72)
