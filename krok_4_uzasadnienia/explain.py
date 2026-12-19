"""
STEP 4: Recommendation Explainability & RAG (Evidence-Grounded Rationale + LLM)
Project: Weimar Research Hub (All Scientific Disciplines)
Goal: For any recommended partner, retrieve the strongest overlapping publications
      and reconstructed abstracts from both scholars (Retrieval), augment a grounded
      academic prompt (Augmentation), and generate a concrete collaboration rationale
      via live LLM (Groq / Gemini / OpenRouter / Ollama / OpenAI) with deterministic fallback.
"""

import json
import re
import sys
from pathlib import Path

CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import PROFILES_FILE
from llm_client import llm_client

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


def _clean_abstract(raw, limit=420):
    text = re.sub(r"^abstract[\s:.\-]+", "", (raw or "").strip(), flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        return text[:limit].rsplit(" ", 1)[0] + "..."
    return text


def find_best_matching_publications(pubs_a, pubs_b):
    """
    Retrieval step (RAG): Ranks all publication pairs (p_A, p_B) by lexical and
    topical overlap and returns the top anchor pair plus supporting publications.
    """
    invalid_titles = {"Brak tytułu", "Bez tytułu", "Untitled publication", ""}
    valid_a = [p for p in pubs_a if (p.get("title") or "").strip() not in invalid_titles]
    valid_b = [p for p in pubs_b if (p.get("title") or "").strip() not in invalid_titles]

    if not valid_a:
        valid_a = [{"title": "Recent research portfolio", "publication_year": 2024, "abstract": "", "topics": []}]
    if not valid_b:
        valid_b = [{"title": "Recent research portfolio", "publication_year": 2024, "abstract": "", "topics": []}]

    scored_pairs = []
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

            scored_pairs.append({
                "score": score,
                "pub_a": pa,
                "pub_b": pb,
                "overlap_keywords": common_words[:8],
                "common_topics": list(common_topics)[:4],
            })

    scored_pairs.sort(key=lambda x: x["score"], reverse=True)
    best = scored_pairs[0]

    # Supporting context: top 2 distinct publications from each scholar for richer RAG grounding
    context_a = [best["pub_a"]] + [p for p in valid_a if p is not best["pub_a"]][:1]
    context_b = [best["pub_b"]] + [p for p in valid_b if p is not best["pub_b"]][:1]
    best["context_pubs_a"] = context_a
    best["context_pubs_b"] = context_b
    return best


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

    def explain_recommendation(self, source_id, target_id, rec_type="complementarity", use_llm=True):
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

        # 1. RETRIEVAL (RAG)
        evidence = find_best_matching_publications(
            source.get("publications", []),
            target.get("publications", [])
        )
        pub_a = evidence["pub_a"]
        pub_b = evidence["pub_b"]
        keywords = evidence["overlap_keywords"]

        title_a = pub_a.get("title", "Selected baseline publication")
        year_a = pub_a.get("publication_year") or "n.d."
        abs_a_excerpt = _clean_abstract(pub_a.get("abstract"), limit=240)

        title_b = pub_b.get("title", "Selected partner publication")
        year_b = pub_b.get("publication_year") or "n.d."
        abs_b_excerpt = _clean_abstract(pub_b.get("abstract"), limit=240)

        kw_str = ", ".join(keywords[:6]) if keywords else "convergent quantitative and analytical methodology"

        comps_a = set(source.get("competencies") or [])
        comps_b = set(target.get("competencies") or [])
        unique_b = sorted(list(comps_b - comps_a))[:5]
        shared_comps = sorted(list(comps_a.intersection(comps_b)))[:5]

        # 2. AUGMENTATION (Build grounded RAG context from retrieved OpenAlex abstracts)
        ctx_blocks_a = []
        for idx, p in enumerate(evidence["context_pubs_a"], 1):
            ab = _clean_abstract(p.get("abstract"), limit=420)
            ctx_blocks_a.append(
                f"[A{idx}] \"{p.get('title')}\" ({p.get('publication_year') or 'n.d.'})\n"
                f"Abstract: {ab or 'Not available in OpenAlex.'}"
            )

        ctx_blocks_b = []
        for idx, p in enumerate(evidence["context_pubs_b"], 1):
            ab = _clean_abstract(p.get("abstract"), limit=420)
            ctx_blocks_b.append(
                f"[B{idx}] \"{p.get('title')}\" ({p.get('publication_year') or 'n.d.'})\n"
                f"Abstract: {ab or 'Not available in OpenAlex.'}"
            )

        rag_context_text = (
            f"RESEARCHER A: {name_a} — {affil_a} | Field: {field_a} ({domain_a})\n"
            f"Competencies A: {', '.join(list(comps_a)[:6])}\n"
            + "\n".join(ctx_blocks_a)
            + "\n\n"
            + f"RESEARCHER B: {name_b} — {affil_b} | Field: {field_b} ({domain_b})\n"
            + f"Competencies B: {', '.join(list(comps_b)[:6])}\n"
            + "\n".join(ctx_blocks_b)
            + f"\n\nRETRIEVED BRIDGE TERMS: {kw_str}"
        )

        strategy_instruction = (
            "Match Strategy: TOPIC SIMILARITY — focus on deep shared technical problems, aligned methodology, "
            "and joint benchmarks within the same scientific front."
            if rec_type == "similarity" else
            "Match Strategy: SKILL COMPLEMENTARITY — focus on how their distinct disciplinary toolkits combine "
            "synergistically across disciplines to unlock research neither scholar could execute alone."
        )

        system_prompt = (
            "You are a senior European research grant advisor for the Weimar Research Hub (Poland, Germany, France). "
            "Write strictly grounded, concise academic collaboration rationales using ONLY the retrieved OpenAlex "
            "publications and abstracts provided. Never invent papers, datasets, or metrics not present in the context. "
            "Output plain text (no markdown bolding ** or headers #) in 3 crisp paragraphs: "
            "(1) Core Collaboration Thesis, (2) Grounded Publication Evidence citing the exact paper titles and years from [A1]/[B1], "
            "and (3) Concrete Joint Research Direction & European Grant Fit (e.g., Horizon Europe / NCN–DFG–ANR). "
            "Keep total length between 120 and 180 words."
        )

        user_prompt = f"{strategy_instruction}\n\nRETRIEVED EVIDENCE:\n{rag_context_text}"

        # 3. GENERATION (Live LLM via UniversalLLMClient, with clean deterministic fallback)
        used_llm = False
        llm_provider = None
        llm_model = None
        latency_ms = None
        fallback_reason = None

        if use_llm:
            llm_res = llm_client.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.35,
                max_tokens=420,
                expect_json=False,
            )
            if llm_res.get("ok") and llm_res.get("text"):
                used_llm = True
                rationale_text = llm_res["text"]
                llm_provider = llm_res.get("provider_label")
                llm_model = llm_res.get("model")
                latency_ms = llm_res.get("latency_ms")
                engine_used = f"RAG + {llm_provider} ({llm_model})"
                mode_title = (
                    "Topic Similarity (RAG + LLM)"
                    if rec_type == "similarity"
                    else "Skill Complementarity (RAG + LLM)"
                )
            else:
                if llm_client.resolve_active_provider(check_ollama=False)[0] is not None:
                    fallback_reason = llm_res.get("error")

        if not used_llm:
            engine_used = "Deterministic RAG Fallback (No LLM Active)"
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
            "engine": engine_used,
            "used_llm": used_llm,
            "provider": llm_provider,
            "model": llm_model,
            "latency_ms": latency_ms,
            "fallback_reason": fallback_reason,
            "rag_context_stats": {
                "retrieved_publications": len(evidence["context_pubs_a"]) + len(evidence["context_pubs_b"]),
                "context_chars": len(rag_context_text),
            },
            "rag_context_preview": rag_context_text,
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
                    "abstract_excerpt": abs_a_excerpt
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
                    "abstract_excerpt": abs_b_excerpt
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
        print(f"[{res['engine']}]\n")
        print(res["detailed_explanation"])
