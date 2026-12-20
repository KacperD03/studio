"""
STEP 5: Collaboration Proposal Generator (All Scientific Disciplines + Live LLM)
Project: Weimar Research Hub
Goal: For 2–3 selected researchers, synthesize a coherent joint grant proposal:
      project title, acronym, scientific rationale, WP1–WP4 work packages,
      36-month roadmap, and expected outcomes grounded in OpenAlex publications.
Technologies: Universal LLM Client (Groq / Gemini / OpenRouter / Ollama / OpenAI) + structured fallback.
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


def shorten_skill(skill):
    """Shortens overly verbose OpenAlex topic labels into crisp academic phrases."""
    if not skill:
        return "specialized research methods"
    words = skill.split()
    return " ".join(words[:4]) if len(words) > 4 else skill


def _clean_snippet(raw, limit=260):
    text = re.sub(r"^abstract[\s:.\-]+", "", (raw or "").strip(), flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        return text[:limit].rsplit(" ", 1)[0] + "..."
    return text


class ProposalGenerator:
    def __init__(self, data_file=PROFILES_FILE):
        path = Path(data_file)
        if not path.exists():
            path = ROOT_DIR / "krok_2_profilowanie" / "researchers_profiled.json"
        if not path.exists():
            path = ROOT_DIR / "data" / "researchers.json"

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.by_id = {r["openalex_id"]: r for r in data}

    def _try_llm_proposal(self, selected, focus_topic=""):
        """Calls the configured LLM to synthesize a complete structured JSON grant proposal."""
        invalid_titles = {"Brak tytułu", "Bez tytułu", "Untitled publication", ""}
        member_blocks = []
        for idx, r in enumerate(selected, 1):
            pubs = [
                p for p in (r.get("publications") or [])
                if (p.get("title") or "").strip() not in invalid_titles
            ][:2]
            pub_lines = []
            for p in pubs:
                ab = _clean_snippet(p.get("abstract"), limit=240)
                pub_lines.append(
                    f"  - \"{p.get('title')}\" ({p.get('publication_year') or 'n.d.'})"
                    + (f": {ab}" if ab else "")
                )
            member_blocks.append(
                f"PARTNER P{idx}: {r.get('name')} — {r.get('affiliation_full') or r.get('affiliation')} ({r.get('country')})\n"
                f"  Domain: {r.get('primary_domain')} | Discipline: {r.get('field')}\n"
                f"  Competencies: {', '.join((r.get('competencies') or [])[:6])}\n"
                f"  Recent OpenAlex works:\n" + ("\n".join(pub_lines) if pub_lines else "  - Peer-reviewed portfolio")
            )

        n_wps = len(selected) + 1
        focus_line = f"\nREQUIRED STRATEGIC FOCUS / CALL THEME: {focus_topic}\n" if focus_topic else ""

        system_prompt = (
            "You are a senior Horizon Europe and Weimar Triangle (NCN-DFG-ANR) grant proposal architect. "
            "Given 2 or 3 real researchers and their OpenAlex publications, synthesize an original, rigorous, "
            "interdisciplinary joint research proposal grounded strictly in their actual papers and competencies. "
            "Return ONLY valid JSON matching the exact schema requested. Do not wrap in commentary."
        )

        user_prompt = (
            f"Design a 36-month European collaborative grant proposal uniting these researchers:\n\n"
            + "\n\n".join(member_blocks)
            + focus_line
            + "\nReturn ONLY a JSON object with this exact structure:\n"
            "{\n"
            '  "acronym": "SHORT-ACRONYM (e.g. WEIMAR-NEURO-AI)",\n'
            '  "project_title": "Specific, publication-grade grant title (10-18 words)",\n'
            '  "scientific_rationale": "Concise 3-4 sentence executive rationale explaining the specific synergy between these scholars\' actual methods and papers.",\n'
            '  "work_packages": [\n'
            '    {\n'
            '      "wp_id": "WP1",\n'
            '      "title": "Specific technical WP title",\n'
            '      "leader": "Researcher Name (Affiliation, Country)",\n'
            '      "duration": "M1-M24",\n'
            '      "tasks": ["Concrete task 1 referencing their methods/paper", "Concrete task 2", "Concrete task 3"],\n'
            '      "deliverable": "D1.1 - Concrete artifact, dataset, or validated model"\n'
            '    }\n'
            '  ],\n'
            f'  "timeline_milestones": [\n'
            '    {"phase": "Year 1 (M1-M12)", "title": "Short phase title", "details": "Concrete milestone sentence."},\n'
            '    {"phase": "Year 2 (M13-M24)", "title": "Short phase title", "details": "Concrete milestone sentence."},\n'
            '    {"phase": "Year 3 (M25-M36)", "title": "Short phase title", "details": "Concrete milestone sentence."}\n'
            '  ],\n'
            '  "expected_outcomes": {\n'
            '    "publications": ["Specific Q1 journal target / paper theme 1", "Conference / paper theme 2"],\n'
            '    "software_and_artifacts": ["Specific open-source tool or benchmark 1", "Dataset or protocol 2"],\n'
            '    "international_impact": "2-sentence concrete summary of trilateral/bilateral European scientific impact and PhD mobility."\n'
            '  }\n'
            "}\n"
            f"IMPORTANT: Generate exactly {n_wps} work_packages (WP1..WP{len(selected)} led by P1..P{len(selected)}, plus WP{n_wps} for cross-consortium integration & validation). Output strict JSON with no comments or markdown fences."
        )

        return llm_client.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.4,
            max_tokens=2400,
            expect_json=True,
        )

    def generate_proposal(self, researcher_ids, focus_topic="", use_llm=True):
        """Generates a structured English research collaboration proposal for 2 or 3 researchers."""
        if not (2 <= len(researcher_ids) <= 3):
            return {"error": "Please select exactly 2 or 3 researchers."}

        selected = [self.by_id.get(rid) for rid in researcher_ids if self.by_id.get(rid)]
        if len(selected) != len(researcher_ids):
            return {"error": "One or more selected researchers could not be found."}

        focus_topic = (focus_topic or "").strip()
        names = [r.get("name") for r in selected]
        affils = [f"{r.get('affiliation')} ({r.get('country')})" for r in selected]
        countries = sorted(list({r.get("country") for r in selected if r.get("country")}))
        is_weimar_triangle = set(countries) == {"PL", "DE", "FR"}
        domains = [r.get("primary_domain", "Multidisciplinary Science") for r in selected]
        fields = [r.get("field", "Research") for r in selected]

        codes = []
        phrases = []
        for dom in domains:
            code, phrase = DOMAIN_META.get(dom, ("SCI", "Interdisciplinary Research"))
            if code not in codes:
                codes.append(code)
            if phrase not in phrases:
                phrases.append(phrase)

        focus_skills = [
            shorten_skill((r.get("competencies") or [r.get("field", "Research")])[0])
            for r in selected
        ]

        # Build clean deterministic baseline first (guarantees valid schema even on partial LLM JSON)
        acronym = f"WEIMAR-{'-'.join(codes[:3])}"
        if focus_topic:
            project_title = (
                f"{focus_topic}: Cross-Disciplinary Framework Integrating "
                f"{phrases[0]} with {phrases[-1] if len(phrases) > 1 else focus_skills[-1]}"
            )
        elif len(phrases) == 1:
            project_title = (
                f"European Collaborative Platform for {phrases[0]}: "
                f"Synergizing {focus_skills[0]} and {focus_skills[1]}"
            )
        elif len(phrases) == 2:
            project_title = (
                f"Interdisciplinary Integration of {phrases[0]} and {phrases[1]} "
                f"Enabled by {focus_skills[0]}"
            )
        else:
            project_title = (
                f"Trilateral Research Initiative Bridging {phrases[0]}, "
                f"{phrases[1]}, and {phrases[2]}"
            )

        unique_fields = ", ".join(dict.fromkeys(fields))
        focus_sentence = (
            f' Specifically aligned with the priority theme "{focus_topic}", the consortium targets measurable scientific and translational impact.'
            if focus_topic else ""
        )
        rationale = (
            f"This initiative unites complementary research groups from {', '.join(affils)} to tackle "
            f"complex scientific challenges spanning {unique_fields}. Combining proven methodological assets "
            f"({'; '.join(focus_skills)}) enables a seamless transition from theoretical foundations to "
            f"cross-institutional validation at the European scale.{focus_sentence}"
        )

        work_packages = []
        competency_division = {}
        invalid_titles = {"Brak tytułu", "Bez tytułu", "Untitled publication", ""}

        for idx, r in enumerate(selected, 1):
            r_name = r.get("name")
            r_affil = r.get("affiliation")
            r_field = r.get("field", r.get("primary_domain"))
            r_domain = r.get("primary_domain")
            r_skills = [shorten_skill(s) for s in (r.get("competencies") or [])[:4]]
            r_pubs = [p.get("title") for p in r.get("publications", []) if (p.get("title") or "").strip() not in invalid_titles][:1]
            pub_ref = f'"{r_pubs[0]}"' if r_pubs else "the group's prior peer-reviewed portfolio"

            tasks = [
                f"Design and deliver the core research module covering {', '.join(r_skills[:2]) if r_skills else r_field}.",
                f"Extend foundational methodology established in {pub_ref}.",
                f"Host bilateral doctoral visits and conduct local verification at {r_affil}."
            ]
            deliverable = f"D{idx}.1 — Validated {r_field} methodology, open dataset, and technical report"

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
                "deliverable": deliverable,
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

        timeline_milestones = [
            {
                "phase": "Year 1 (M1–M12)",
                "title": "Foundation & Data Alignment",
                "details": "Kick-off workshop, shared data protocols, baseline replication, and initial doctoral mobility."
            },
            {
                "phase": "Year 2 (M13–M24)",
                "title": "Core Methodological Synergy",
                "details": "Cross-WP technical integration, intermediate benchmark validation, and first joint conference papers."
            },
            {
                "phase": "Year 3 (M25–M36)",
                "title": "Validation, Open Science & Scaling",
                "details": "Full-scale validation, open-source artifact release, Q1 journal submissions, and follow-on ERC/Horizon application."
            }
        ]

        funding_programs = [
            "Horizon Europe — Pillar II Collaborative Research",
            "NCN – DFG – ANR Trilateral Weimar Triangle Scheme" if is_weimar_triangle else "Bilateral NCN / DFG / ANR Joint Research Call",
            "ERC Synergy Grant"
        ]

        expected_outcomes = {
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

        # Live LLM Synthesis (merges full LLM-authored content safely)
        used_llm = False
        llm_provider = None
        llm_model = None
        latency_ms = None
        fallback_reason = None
        generation_engine = "Deterministic Fallback (No LLM Active)"

        if use_llm:
            llm_res = self._try_llm_proposal(selected, focus_topic)
            parsed = llm_res.get("json") if llm_res.get("ok") else None
            if isinstance(parsed, dict) and parsed.get("project_title"):
                used_llm = True
                llm_provider = llm_res.get("provider_label")
                llm_model = llm_res.get("model")
                latency_ms = llm_res.get("latency_ms")
                generation_engine = f"{llm_provider} ({llm_model})"

                project_title = str(parsed["project_title"]).strip()
                if parsed.get("acronym"):
                    acronym = str(parsed["acronym"]).strip().upper()[:28]
                if parsed.get("scientific_rationale"):
                    rationale = str(parsed["scientific_rationale"]).strip()

                llm_wps = parsed.get("work_packages")
                if isinstance(llm_wps, list) and len(llm_wps) >= 2:
                    clean_wps = []
                    for i, wp in enumerate(llm_wps[:len(selected) + 1], 1):
                        if not isinstance(wp, dict):
                            continue
                        fallback_wp = work_packages[min(i - 1, len(work_packages) - 1)]
                        tasks_val = wp.get("tasks")
                        if not isinstance(tasks_val, list) or not tasks_val:
                            tasks_val = fallback_wp["tasks"]
                        clean_wps.append({
                            "wp_id": str(wp.get("wp_id") or f"WP{i}"),
                            "title": str(wp.get("title") or fallback_wp["title"]),
                            "leader": str(wp.get("leader") or fallback_wp["leader"]),
                            "duration": str(wp.get("duration") or fallback_wp["duration"]),
                            "deliverable": str(wp.get("deliverable") or fallback_wp["deliverable"]),
                            "tasks": [str(t) for t in tasks_val[:4]],
                        })
                    if clean_wps:
                        work_packages = clean_wps

                llm_ms = parsed.get("timeline_milestones")
                if isinstance(llm_ms, list) and len(llm_ms) == 3:
                    valid_ms = [
                        {
                            "phase": str(m.get("phase") or timeline_milestones[i]["phase"]),
                            "title": str(m.get("title") or timeline_milestones[i]["title"]),
                            "details": str(m.get("details") or timeline_milestones[i]["details"]),
                        }
                        for i, m in enumerate(llm_ms) if isinstance(m, dict)
                    ]
                    if len(valid_ms) == 3:
                        timeline_milestones = valid_ms

                llm_eo = parsed.get("expected_outcomes")
                if isinstance(llm_eo, dict):
                    if isinstance(llm_eo.get("publications"), list) and llm_eo["publications"]:
                        expected_outcomes["publications"] = [str(x) for x in llm_eo["publications"][:4]]
                    if isinstance(llm_eo.get("software_and_artifacts"), list) and llm_eo["software_and_artifacts"]:
                        expected_outcomes["software_and_artifacts"] = [str(x) for x in llm_eo["software_and_artifacts"][:4]]
                    if llm_eo.get("international_impact"):
                        expected_outcomes["international_impact"] = str(llm_eo["international_impact"]).strip()
            else:
                if llm_client.resolve_active_provider(check_ollama=False)[0] is not None:
                    fallback_reason = llm_res.get("error") or "LLM did not return valid JSON"

        proposal = {
            "project_title": project_title,
            "acronym": acronym,
            "focus_topic": focus_topic or None,
            "generation_engine": generation_engine,
            "used_llm": used_llm,
            "provider": llm_provider,
            "model": llm_model,
            "latency_ms": latency_ms,
            "fallback_reason": fallback_reason,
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
            "timeline_milestones": timeline_milestones,
            "expected_outcomes": expected_outcomes
        }

        try:
            from database.db import get_connection
            conn, _ = get_connection()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO collaboration_proposals
                (researcher_ids, researcher_names, project_title, scientific_rationale,
                 competency_division, expected_outcomes)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                json.dumps(researcher_ids),
                json.dumps(names, ensure_ascii=False),
                project_title,
                rationale,
                json.dumps(competency_division, ensure_ascii=False),
                json.dumps(expected_outcomes, ensure_ascii=False)
            ))
            conn.commit()
            conn.close()
        except Exception:
            pass

        return proposal


if __name__ == "__main__":
    gen = ProposalGenerator()
    keys = list(gen.by_id.keys())
    if len(keys) >= 3:
        prop = gen.generate_proposal([keys[0], keys[1], keys[2]])
        print(f"ENGINE:  {prop['generation_engine']}")
        print(f"ACRONYM: {prop['acronym']}")
        print(f"TITLE:   {prop['project_title']}")
