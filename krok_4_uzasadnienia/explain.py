"""
STEP 4: Recommendation Explainability & RAG (Evidence-Grounded Rationale)
Project: Weimar Research Hub (All Scientific Disciplines)
Goal: For any recommended partner, explain why the collaboration is valuable
      by citing concrete publications and reconstructed abstracts from both researchers.
Technologies: RAG (Retrieval-Augmented Generation), optional OpenAI API, SQLite / PostgreSQL.
"""

import json
import os
import re
import sys
from pathlib import Path

CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import PROFILES_FILE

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


def extract_meaningful_terms(pub):
    """Extracts domain-relevant scientific terms from title, abstract, and topics."""
    text = " ".join([
        pub.get("title") or "",
        pub.get("abstract") or "",
        " ".join(pub.get("topics") or [])
    ]).lower()
    words = re.findall(r"\b[a-z]{4,}\b", text)
    return {w for w in words if w not in RAG_STOPWORDS}


def find_best_matching_publications(pubs_a, pubs_b):
    """
    Retrieval step (RAG): Identifies the publication pair (p_A, p_B) with the
    strongest lexical and thematic overlap across both researchers' outputs.
    """
    invalid_titles = {"Brak tytułu", "Bez tytułu", "Untitled publication", ""}
    valid_a = [p for p in pubs_a if (p.get("title") or "").strip() not in invalid_titles]
    valid_b = [p for p in pubs_b if (p.get("title") or "").strip() not in invalid_titles]

    if not valid_a:
        valid_a = [{"title": "Recent research portfolio", "publication_year": 2024, "abstract": "", "topics": []}]
    if not valid_b:
        valid_b = [{"title": "Recent research portfolio", "publication_year": 2024, "abstract": "", "topics": []}]

    best_pair = None
    max_score = -1

    for pa in valid_a:
        terms_a = extract_meaningful_terms(pa)
        topics_a = {t.lower() for t in (pa.get("topics") or [])}
        for pb in valid_b:
            terms_b = extract_meaningful_terms(pb)
            topics_b = {t.lower() for t in (pb.get("topics") or [])}

            common_words = sorted(list(terms_a.intersection(terms_b)))
            common_topics = topics_a.intersection(topics_b)

            score = len(common_words) + 3 * len(common_topics)
            if pa.get("abstract") and pb.get("abstract"):
                score += 1

            if score > max_score:
                max_score = score
                best_pair = {
                    "pub_a": pa,
                    "pub_b": pb,
                    "overlap_keywords": common_words[:6],
                    "common_topics": list(common_topics)[:3]
                }

    return best_pair


class RecommendationExplainer:
    def __init__(self, data_file=PROFILES_FILE):
        path = Path(data_file)
        if not path.exists():
            path = ROOT_DIR / "krok_2_profilowanie" / "researchers_profiled.json"
        if not path.exists():
            path = ROOT_DIR / "data" / "researchers.json"

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.by_id = {r["openalex_id"]: r for r in data}

    def _try_llm_explain(self, prompt):
        """Optional OpenAI API synthesis when OPENAI_API_KEY is configured."""
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            return None
        try:
            import urllib.request
            payload = json.dumps({
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.4,
                "max_tokens": 350
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=payload,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["choices"][0]["message"]["content"].strip()
        except Exception:
            pass
        return None

    def explain_recommendation(self, source_id, target_id, rec_type="complementarity"):
        """Generates an evidence-grounded English RAG explanation citing concrete works."""
        source = self.by_id.get(source_id)
        target = self.by_id.get(target_id)

        if not source or not target:
            return {"error": "One or both researchers could not be found."}

        name_a = source.get("name")
        affil_a = f"{source.get('affiliation')} ({source.get('country')})"
        field_a = source.get("field") or source.get("primary_domain", "Science")
        domain_a = source.get("primary_domain", field_a)

        name_b = target.get("name")
        affil_b = f"{target.get('affiliation')} ({target.get('country')})"
        field_b = target.get("field") or target.get("primary_domain", "Science")
        domain_b = target.get("primary_domain", field_b)

        # Retrieval step (RAG)
        evidence = find_best_matching_publications(
            source.get("publications", []),
            target.get("publications", [])
        )
        pub_a = evidence["pub_a"]
        pub_b = evidence["pub_b"]
        keywords = evidence["overlap_keywords"]

        title_a = pub_a.get("title", "Selected baseline publication")
        year_a = pub_a.get("publication_year") or "n.d."
        raw_abs_a = re.sub(r"^abstract[\s:.\-]+", "", (pub_a.get("abstract") or "").strip(), flags=re.IGNORECASE)
        abs_a_snippet = raw_abs_a[:220].strip()

        title_b = pub_b.get("title", "Selected partner publication")
        year_b = pub_b.get("publication_year") or "n.d."
        raw_abs_b = re.sub(r"^abstract[\s:.\-]+", "", (pub_b.get("abstract") or "").strip(), flags=re.IGNORECASE)
        abs_b_snippet = raw_abs_b[:220].strip()

        kw_str = ", ".join(keywords[:5]) if keywords else "convergent quantitative and analytical methodology"

        comps_a = set(source.get("competencies") or [])
        comps_b = set(target.get("competencies") or [])
        unique_b = sorted(list(comps_b - comps_a))[:4]
        shared_comps = sorted(list(comps_a.intersection(comps_b)))[:4]

        llm_prompt = (
            f"Explain concisely in academic English why scientific collaboration between {name_a} ({affil_a}, {field_a}) "
            f"and {name_b} ({affil_b}, {field_b}) under the '{rec_type}' matching strategy is high-value. "
            f"Explicitly cite Publication A: '{title_a}' ({year_a}) and Publication B: '{title_b}' ({year_b}). "
            f"Bridge terms: {kw_str}."
        )
        llm_text = self._try_llm_explain(llm_prompt)

        if llm_text:
            rationale_text = llm_text
            engine_used = "RAG + OpenAI LLM"
            mode_title = "Topic Similarity (RAG + LLM)" if rec_type == "similarity" else "Skill Complementarity (RAG + LLM)"
        elif rec_type == "similarity":
            engine_used = "Deterministic RAG Evidence Synthesis"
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
            engine_used = "Deterministic RAG Evidence Synthesis"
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
            "engine": engine_used,
            "researcher_a": {
                "id": source_id,
                "name": name_a,
                "affiliation": affil_a,
                "field": field_a,
                "domain": domain_a,
                "cited_publication": {
                    "title": title_a,
                    "year": year_a,
                    "doi": pub_a.get("doi"),
                    "abstract_excerpt": (abs_a_snippet + "...") if abs_a_snippet else ""
                }
            },
            "researcher_b": {
                "id": target_id,
                "name": name_b,
                "affiliation": affil_b,
                "field": field_b,
                "domain": domain_b,
                "cited_publication": {
                    "title": title_b,
                    "year": year_b,
                    "doi": pub_b.get("doi"),
                    "abstract_excerpt": (abs_b_snippet + "...") if abs_b_snippet else ""
                }
            },
            "shared_keywords": keywords,
            "shared_competencies": shared_comps,
            "complementary_skills": unique_b,
            "recommended_grants": [
                "Horizon Europe — Pillar II Collaborative Research",
                "NCN – DFG – ANR Weimar Triangle Joint Call",
                "ERC Synergy Grant"
            ],
            "detailed_explanation": rationale_text
        }


if __name__ == "__main__":
    explainer = RecommendationExplainer()
    keys = list(explainer.by_id.keys())
    if len(keys) >= 2:
        res = explainer.explain_recommendation(keys[0], keys[1], rec_type="complementarity")
        print(res["detailed_explanation"])
