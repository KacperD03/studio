# Weimar Research Hub — Full Standalone Application (`etap1_prototyp`)

This folder contains a **100% self-contained English version** of the complete **Weimar Research Hub** platform. You can copy or open **only this folder** on any machine with Python 3 installed and launch the full interactive web application immediately (zero mandatory `pip` packages — uses Flask & NumPy when available, or automatically runs via Python's built-in HTTP server).

---

## Included Features (Full Platform — 100% English GUI & Data)

1. **Researcher Directory (`Directory`)**
   - **825 researchers** across **9 Weimar Triangle universities** (`PL`: AGH, UW, PW; `DE`: TUM, Heidelberg, Humboldt; `FR`: Sorbonne, Paris-Saclay, ENS), including **Prof. Radosław Klimek (AGH)**, with **4,074 OpenAlex publications** and **3,358 reconstructed abstracts**.
   - Instant debounced search (`/` shortcut), country toggle (`PL / DE / FR`), institution & scientific domain filters, sorting (`Most Cited`, `h-index`, `Works`, `A–Z`), and **Quick Spotlight Scholars**.
   - Sticky **Researcher Dossier** with ORCID & OpenAlex links, bibliometric KPIs, English research biography, clickable competency chips, co-author list, and full publications + reconstructed abstracts + DOI links.
2. **Partner Matchmaker (`Matchmaker`)**
   - **Topic Similarity** (128-D publication vector Cosine Similarity + Jaccard topic/competency overlap + discipline match).
   - **Skill Complementarity** (interdisciplinary synergy matrix + methodological bridge score + novel skill ratio).
   - **Compare Side-by-Side** dual matrix contrasting domain peers vs. interdisciplinary partners for the same researcher.
   - Inline **Explain with RAG** evidence drawer citing concrete matching publications, abstract excerpts, shared bridge concepts, and DOI links.
3. **Consortium & Grant Proposal Builder (`Proposal Builder`)**
   - Assemble 2–3 scholars manually or click **Auto-Assemble PL–DE–FR** to build a trilateral, multi-domain Weimar Triangle consortium.
   - Optional **Strategic Focus / Call Theme** input.
   - Generates full Horizon Europe / NCN–DFG–ANR grant briefs (acronym, title, rationale, **WP1–WP4** work packages, 36-month roadmap, outcomes) with **Markdown (`.md`)**, **JSON**, **Copy**, and **Print / Save PDF** export.
4. **Analytics & Evaluation (`Analytics & Evaluation`)**
   - Interactive distribution charts for all 9 institutions and 9 scientific domains (click any bar to filter the directory).
   - Full **24-scenario quantitative evaluation table** (`Precision@5: 88.3%`, `MAP@10: 90.9%` vs. `30.0%` random baseline) with **`Test Live →`** links and expert evaluation of 10 generated proposals (`4.87 / 5.00`).

---

## How to Run (From This Folder Only)

```bash
cd etap1_prototyp
python app.py
```

Open **`http://localhost:5050`** in your browser.

*(Optional terminal checks: `python krok1_dane_openalex.py` and `python krok2_profilowanie_i_rekomendacje.py`.)*
