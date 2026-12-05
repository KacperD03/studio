"""
STEP 5: Collaboration Proposal Generator (All Scientific Disciplines)
Project: Weimar Research Hub
Goal: For 2–3 selected researchers, automatically generate a coherent joint research title,
      scientific rationale, work package division (WP1–WP4), timeline, and expected outcomes.
Technologies: Optional OpenAI API / deterministic structured semantic generator, Python.
"""

import json
import os
import sys
from pathlib import Path

CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import PROFILES_FILE

# Short domain codes and academic phrases for project titles & acronyms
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
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            return None
        try:
            import urllib.request
            desc = "\n".join([
                f"- {r['name']} ({r['affiliation']}, {r['country']}): discipline {r.get('field')}, competencies: {', '.join(r.get('competencies', [])[:4])}"
                for r in selected
            ])
            focus_clause = f"\nRequested strategic focus: {focus_topic}" if focus_topic else ""
            prompt = (
                f"Propose a joint European research grant project in English for the following consortium:\n{desc}{focus_clause}\n"
                f"Return valid JSON only with keys: project_title (string), acronym (string), scientific_rationale (string)."
            )
            payload = json.dumps({
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0.5,
                "max_tokens": 420
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=payload,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                return json.loads(body["choices"][0]["message"]["content"])
        except Exception:
            pass
        return None

    def generate_proposal(self, researcher_ids, focus_topic=""):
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

        llm_override = self._try_llm_proposal(selected, focus_topic)

        if llm_override and llm_override.get("project_title"):
            project_title = llm_override["project_title"]
            acronym = llm_override.get("acronym", f"WEIMAR-{'-'.join(codes[:3])}")
            rationale = llm_override.get("scientific_rationale", "")
            generation_engine = "OpenAI LLM + Structured Synthesis"
        else:
            generation_engine = "Structured Semantic Synthesis"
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
                f" Specifically aligned with the priority theme \"{focus_topic}\", the consortium targets measurable scientific and translational impact."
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

            role_desc = {
                "role_title": f"Work Package WP{idx} Leader",
                "affiliation": f"{r_affil} ({r.get('country')})",
                "domain": f"{r_field} ({r_domain})",
                "contributed_competencies": r_skills,
                "reference_publication": r_pubs[0] if r_pubs else None,
                "key_tasks": tasks
            }
            competency_division[r_name] = role_desc

            work_packages.append({
                "wp_id": f"WP{idx}",
                "title": f"Specialized Research Stream: {r_field}",
                "leader": f"{r_name} ({r_affil}, {r.get('country')})",
                "duration": f"M1–M{24 if idx == 1 else 28}",
                "deliverable": deliverable,
                "tasks": tasks
            })

        integration_wp_id = f"WP{len(selected) + 1}"
        work_packages.append({
            "wp_id": integration_wp_id,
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

        proposal = {
            "project_title": project_title,
            "acronym": acronym,
            "focus_topic": focus_topic or None,
            "generation_engine": generation_engine,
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
        print(f"TITLE:   {prop['project_title']}\nACRONYM: {prop['acronym']}")
