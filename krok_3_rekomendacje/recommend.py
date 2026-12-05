"""
STEP 3: Partner Recommendation Engine (All Scientific Disciplines)
Project: Weimar Research Hub
Goal: Two distinct partner recommendation mechanisms across Poland, Germany & France:
      1. Topic Similarity — identifies domain peers with closely aligned publication vectors
      2. Skill Complementarity — pairs researchers from synergistic, complementary domains
         while preserving a meaningful methodological bridge.
Technologies: Python, NumPy (with pure-Python fallback), Cosine Similarity, TF-IDF + SVD Embeddings.
"""

import json
import math
import sys
from pathlib import Path

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import PROFILES_FILE

# Legacy Polish -> English domain mapping for backwards compatibility
DOMAIN_ALIASES = {
    "Informatyka i Sztuczna Inteligencja": "Computer Science & AI",
    "Medycyna i Nauki o Zdrowiu": "Medicine & Health Sciences",
    "Biologia, Genetyka i Biotechnologia": "Biology, Genetics & Biotechnology",
    "Fizyka, Astronomia i Technologie Kwantowe": "Physics, Astronomy & Quantum Tech",
    "Chemia i Inżynieria Materiałowa": "Chemistry & Materials Science",
    "Inżynieria, Energetyka i Robotyka": "Engineering, Energy & Robotics",
    "Matematyka i Statystyka": "Mathematics & Statistics",
    "Nauki o Ziemi, Klimacie i Środowisku": "Earth, Climate & Environmental Science",
    "Nauki Społeczne, Ekonomia i Psychologia": "Social Sciences, Economics & Psychology",
}

# Interdisciplinary synergy matrix across all major scientific domains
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


def normalize_domain(domain):
    if not domain:
        return ""
    return DOMAIN_ALIASES.get(domain, domain)


def cosine_similarity(v1, v2):
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    if HAS_NUMPY:
        a = np.asarray(v1, dtype=np.float64)
        b = np.asarray(v2, dtype=np.float64)
        na = np.linalg.norm(a)
        nb = np.linalg.norm(b)
        if na > 1e-9 and nb > 1e-9:
            return float(np.dot(a, b) / (na * nb))
        return 0.0
    dot = sum(x * y for x, y in zip(v1, v2))
    na = math.sqrt(sum(x * x for x in v1))
    nb = math.sqrt(sum(y * y for y in v2))
    return float(dot / (na * nb)) if (na > 1e-9 and nb > 1e-9) else 0.0


def jaccard_similarity(set1, set2):
    s1 = {x.lower() for x in set1}
    s2 = {x.lower() for x in set2}
    if not s1 or not s2:
        return 0.0
    return len(s1.intersection(s2)) / len(s1.union(s2))


def get_domain_synergy(domain_a, domain_b, field_a=None, field_b=None):
    """Returns interdisciplinary synergy weight between two research domains."""
    da = normalize_domain(domain_a)
    db = normalize_domain(domain_b)
    if not da or not db:
        return 0.5
    if field_a and field_b and field_a == field_b:
        return 0.20
    if da == db:
        if field_a and field_b and field_a != field_b:
            return 0.60
        return 0.15
    return INTERDISCIPLINARY_SYNERGY.get(
        (da, db),
        INTERDISCIPLINARY_SYNERGY.get((db, da), 0.78)
    )


class PartnerRecommender:
    def __init__(self, data_file=PROFILES_FILE):
        path = Path(data_file)
        if not path.exists():
            path = ROOT_DIR / "krok_2_profilowanie" / "researchers_profiled.json"
        if not path.exists():
            path = ROOT_DIR / "data" / "researchers.json"

        with open(path, "r", encoding="utf-8") as f:
            self.researchers = json.load(f)

        self.by_id = {r["openalex_id"]: r for r in self.researchers}
        self.id_to_idx = {r["openalex_id"]: i for i, r in enumerate(self.researchers)}

        # Pre-normalized 128-D embedding matrix for fast vectorized Cosine Similarity
        dim = len(self.researchers[0].get("embedding", [])) if self.researchers else 0
        if HAS_NUMPY and dim > 0:
            mat = np.array([r.get("embedding", [0.0] * dim) for r in self.researchers], dtype=np.float64)
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            norms[norms < 1e-9] = 1.0
            self.emb_matrix = mat / norms
        else:
            self.emb_matrix = None

    def _get_all_cosines(self, source_id):
        if self.emb_matrix is not None and source_id in self.id_to_idx:
            src_vec = self.emb_matrix[self.id_to_idx[source_id]]
            return self.emb_matrix @ src_vec
        src = self.by_id.get(source_id)
        if not src:
            return None
        src_emb = src.get("embedding", [])
        if not src_emb:
            return None
        return [sum(a * b for a, b in zip(src_emb, r.get("embedding", []))) for r in self.researchers]

    def recommend_by_similarity(
        self, source_id, top_k=5, country_filter=None, different_country_only=False, domain_filter=None
    ):
        """
        Recommendation by TOPIC SIMILARITY.
        Finds domain peers with closely aligned research specializations and publication vectors.
        """
        source = self.by_id.get(source_id)
        if not source:
            return []

        cosines = self._get_all_cosines(source_id)
        topics_source = source.get("topics", [])
        comps_source = source.get("competencies", [])
        source_country = source.get("country")
        source_domain = normalize_domain(source.get("primary_domain"))
        source_field = source.get("field")

        candidates = []
        for idx, r in enumerate(self.researchers):
            cand_id = r["openalex_id"]
            if cand_id == source_id:
                continue
            if country_filter and r.get("country") != country_filter:
                continue
            if different_country_only and r.get("country") == source_country:
                continue
            if domain_filter and normalize_domain(r.get("primary_domain")) != normalize_domain(domain_filter):
                continue

            cos_sim = float(cosines[idx]) if cosines is not None else cosine_similarity(
                source.get("embedding", []), r.get("embedding", [])
            )
            cos_sim = max(0.0, min(1.0, cos_sim))

            topics_cand = r.get("topics", [])
            comps_cand = r.get("competencies", [])
            cand_domain = normalize_domain(r.get("primary_domain"))

            jac_topics = jaccard_similarity(topics_source, topics_cand)
            jac_comps = jaccard_similarity(comps_source, comps_cand)
            same_field_bonus = 1.0 if r.get("field") == source_field else (0.5 if cand_domain == source_domain else 0.0)

            final_score = 0.60 * cos_sim + 0.15 * jac_topics + 0.10 * jac_comps + 0.15 * same_field_bonus
            final_score = max(0.0, min(1.0, final_score))

            shared_topics = sorted(list(set(topics_source).intersection(set(topics_cand))))
            shared_competencies = sorted(list(set(comps_source).intersection(set(comps_cand))))
            highlights = (shared_competencies or shared_topics)[:3]

            candidates.append({
                "researcher": dict(r),
                "score": round(final_score, 4),
                "metric_type": "similarity",
                "similarity_score": round(cos_sim, 4),
                "shared_topics": shared_topics[:5],
                "shared_competencies": shared_competencies[:5],
                "score_breakdown": {
                    "semantic_cosine": round(cos_sim, 3),
                    "topic_jaccard": round(jac_topics, 3),
                    "competency_jaccard": round(jac_comps, 3),
                    "discipline_alignment": round(same_field_bonus, 2),
                },
                "rationale": (
                    f"Strong thematic alignment ({final_score*100:.1f}%) with publication vector cosine {cos_sim:.2f} "
                    f"in {r.get('field')}. "
                    f"Shared focus: {', '.join(highlights) if highlights else 'closely related research methodology'}."
                )
            })

        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates[:top_k]

    def recommend_by_complementarity(
        self, source_id, top_k=5, country_filter=None, different_country_only=False, domain_filter=None
    ):
        """
        Recommendation by SKILL COMPLEMENTARITY.
        Pairs researchers from synergistic, distinct domains (e.g., AI + Medicine, Physics + Materials)
        who share a moderate methodological bridge (~0.30 cosine) without duplicating skills.
        """
        source = self.by_id.get(source_id)
        if not source:
            return []

        cosines = self._get_all_cosines(source_id)
        comps_source = set(source.get("competencies", []))
        domain_source = normalize_domain(source.get("primary_domain"))
        field_source = source.get("field")
        source_country = source.get("country")

        candidates = []
        for idx, r in enumerate(self.researchers):
            cand_id = r["openalex_id"]
            if cand_id == source_id:
                continue
            if country_filter and r.get("country") != country_filter:
                continue
            if different_country_only and r.get("country") == source_country:
                continue
            if domain_filter and normalize_domain(r.get("primary_domain")) != normalize_domain(domain_filter):
                continue

            cos_sim = float(cosines[idx]) if cosines is not None else cosine_similarity(
                source.get("embedding", []), r.get("embedding", [])
            )
            cos_sim = max(0.0, min(1.0, cos_sim))

            domain_cand = normalize_domain(r.get("primary_domain"))
            field_cand = r.get("field")
            comps_cand = set(r.get("competencies", []))

            synergy = get_domain_synergy(domain_source, domain_cand, field_source, field_cand)
            bridge_score = math.exp(-((cos_sim - 0.30) ** 2) / (2 * (0.28 ** 2)))

            unique_added = sorted(list(comps_cand - comps_source))
            common_ground = sorted(list(comps_source.intersection(comps_cand)))
            unique_ratio = len(unique_added) / max(1, len(comps_cand))

            comp_score = 0.50 * synergy + 0.32 * bridge_score + 0.18 * unique_ratio
            comp_score = max(0.0, min(1.0, comp_score))

            candidates.append({
                "researcher": dict(r),
                "score": round(comp_score, 4),
                "metric_type": "complementarity",
                "synergy_weight": round(synergy, 3),
                "similarity_baseline": round(cos_sim, 3),
                "partner_unique_skills": unique_added[:5],
                "common_ground": common_ground[:3],
                "score_breakdown": {
                    "domain_synergy": round(synergy, 3),
                    "methodological_bridge": round(bridge_score, 3),
                    "novel_skill_ratio": round(unique_ratio, 3),
                    "semantic_cosine": round(cos_sim, 3),
                },
                "rationale": (
                    f"High interdisciplinary synergy ({comp_score*100:.1f}%): [{field_source}] + [{field_cand}]. "
                    f"Partner contributes complementary expertise in {', '.join(unique_added[:3]) if unique_added else 'adjacent research methods'}."
                )
            })

        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates[:top_k]


if __name__ == "__main__":
    recommender = PartnerRecommender()
    if recommender.researchers:
        sample = recommender.researchers[0]
        s_id = sample["openalex_id"]
        print(f"Test for: {sample['name']} ({sample['affiliation']}, {sample['field']})")
        print("\n--- TOPIC SIMILARITY ---")
        for rec in recommender.recommend_by_similarity(s_id, top_k=3, different_country_only=True):
            print(f"  [{rec['score']*100:.1f}%] {rec['researcher']['name']} ({rec['researcher']['affiliation']}, {rec['researcher']['field']})")
        print("\n--- SKILL COMPLEMENTARITY ---")
        for rec in recommender.recommend_by_complementarity(s_id, top_k=3, different_country_only=True):
            print(f"  [{rec['score']*100:.1f}%] {rec['researcher']['name']} ({rec['researcher']['affiliation']}, {rec['researcher']['field']})")
