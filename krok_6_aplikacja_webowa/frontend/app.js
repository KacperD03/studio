/* ==========================================================================
   Weimar Research Hub — Frontend Controller (Minimalist Professional UI)
   ========================================================================== */

const PAGE_SIZE = 20;

const state = {
  view: "directory",
  stats: null,
  benchmarks: null,
  benchmarkFilter: "all",

  catalogAll: [],
  filtered: [],
  page: 1,
  filters: {
    q: "",
    country: "",
    affiliation: "",
    domain: "",
    sort: "cited",
  },
  activeId: null,
  activeDossier: null,

  matchSource: null,
  matchMode: "complementarity",
  ragCache: {},
  ragOpen: {},
  ragCtxOpen: {},

  consortium: [],
  proposal: null,

  llmStatus: null,
  profileLlmCache: {},
};

const COUNTRY_NAMES = {
  PL: "Poland",
  DE: "Germany",
  FR: "France",
};

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function cleanDisplayTitle(raw) {
  if (!raw) return "Untitled publication";
  return String(raw)
    .replace(/<\/?(i|em|b|strong|sup|sub|scp)>/gi, "")
    .replace(/\$\$+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

function fmtNum(n) {
  return Number(n || 0).toLocaleString("en-US");
}

function countryBadge(country, extraText) {
  const c = escapeHtml(country || "");
  const label = extraText ? `${c} · ${escapeHtml(extraText)}` : c;
  return `<span class="country-tag"><span class="c-dot ${c}"></span>${label}</span>`;
}

function showToast(message) {
  const stack = document.getElementById("toast-stack");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 180ms ease";
    setTimeout(() => el.remove(), 200);
  }, 2400);
}

function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

/* ==========================================================================
   Init & Navigation
   ========================================================================== */

async function initApp() {
  bindInputs();

  try {
    const [statsRes, benchRes, allRes, llmRes] = await Promise.all([
      fetch("/api/stats").then(r => r.json()),
      fetch("/api/benchmarks").then(r => r.json()),
      fetch("/api/researchers?sort=cited").then(r => r.json()),
      fetch("/api/llm/status").then(r => r.json()),
    ]);

    state.stats = statsRes;
    state.benchmarks = benchRes;
    state.catalogAll = allRes.results || [];
    state.filtered = state.catalogAll;
    state.llmStatus = llmRes;

    renderHeaderPulse();
    renderLlmStatus();
    populateFilterDropdowns();
    renderDirectoryList();
    renderAnalytics();
    renderConsortiumSidebar();
    updateConsortiumDock();

    const defaultScholar = state.catalogAll[0];
    if (defaultScholar) {
      await selectDossier(defaultScholar.openalex_id);
      state.matchSource = defaultScholar;
      renderMatchAnchor();
    }
  } catch (err) {
    console.error("Init error:", err);
    showToast("Failed to load data.");
  }
}

function bindInputs() {
  const searchEl = document.getElementById("dir-search");
  searchEl.addEventListener("input", debounce(() => {
    state.filters.q = searchEl.value.trim();
    fetchFilteredDirectory();
  }, 150));

  document.getElementById("dir-institution").addEventListener("change", e => {
    state.filters.affiliation = e.target.value;
    fetchFilteredDirectory();
  });
  document.getElementById("dir-domain").addEventListener("change", e => {
    state.filters.domain = e.target.value;
    fetchFilteredDirectory();
  });
  document.getElementById("dir-sort").addEventListener("change", e => {
    state.filters.sort = e.target.value;
    fetchFilteredDirectory();
  });

  document.addEventListener("keydown", e => {
    if (e.key === "/" && document.activeElement.tagName !== "INPUT" && document.activeElement.tagName !== "TEXTAREA") {
      e.preventDefault();
      if (state.view !== "directory") switchView("directory");
      searchEl.focus();
    } else if (e.key === "Escape") {
      document.querySelectorAll(".dropdown-menu").forEach(m => m.classList.remove("open"));
    }
  });

  setupAutocomplete("match-switch-input", "match-switch-menu", researcher => {
    state.matchSource = researcher;
    state.ragOpen = {};
    renderMatchAnchor();
    loadMatchmaker();
  });

  setupAutocomplete("prop-add-input", "prop-add-menu", researcher => {
    addToConsortium(researcher);
  });

  document.addEventListener("click", e => {
    if (!e.target.closest(".switcher-wrap")) {
      document.querySelectorAll(".dropdown-menu").forEach(m => m.classList.remove("open"));
    }
  });
}

function setupAutocomplete(inputId, menuId, onPick) {
  const input = document.getElementById(inputId);
  const menu = document.getElementById(menuId);

  const renderMatches = () => {
    const q = input.value.trim().toLowerCase();
    const list = q
      ? state.catalogAll.filter(r =>
          r.name.toLowerCase().includes(q) ||
          r.affiliation.toLowerCase().includes(q) ||
          (r.field || "").toLowerCase().includes(q)
        ).slice(0, 10)
      : state.catalogAll.slice(0, 8);

    if (!list.length) {
      menu.innerHTML = `<div class="dropdown-item" style="color:var(--ink-muted);cursor:default;">No matching researchers</div>`;
    } else {
      menu.innerHTML = list.map(r => `
        <div class="dropdown-item" data-id="${escapeHtml(r.openalex_id)}">
          <div>
            <strong>${escapeHtml(r.name)}</strong>
            <div style="font-size:0.75rem;color:var(--ink-muted);">${escapeHtml(r.field || r.primary_domain)}</div>
          </div>
          ${countryBadge(r.country, r.affiliation)}
        </div>
      `).join("");

      menu.querySelectorAll(".dropdown-item[data-id]").forEach(el => {
        el.addEventListener("click", () => {
          const picked = state.catalogAll.find(x => x.openalex_id === el.dataset.id);
          if (picked) onPick(picked);
          input.value = "";
          menu.classList.remove("open");
        });
      });
    }
    menu.classList.add("open");
  };

  input.addEventListener("focus", renderMatches);
  input.addEventListener("input", renderMatches);
}

function switchView(viewName) {
  state.view = viewName;
  document.querySelectorAll(".view-panel").forEach(el => el.classList.remove("active"));
  document.querySelectorAll(".nav-btn").forEach(el => el.classList.remove("active"));

  document.getElementById(`view-${viewName}`).classList.add("active");
  document.getElementById(`nav-${viewName}`).classList.add("active");

  if (viewName === "matchmaker") {
    if (!state.matchSource && state.activeDossier) state.matchSource = state.activeDossier;
    renderMatchAnchor();
    updateModeButtons();
    loadMatchmaker();
  } else if (viewName === "proposals") {
    renderConsortiumSidebar();
  }

  updateConsortiumDock();
  window.scrollTo({ top: 0 });
}

function renderHeaderPulse() {
  if (!state.stats) return;
  const s = state.stats;
  document.getElementById("header-pulse").innerHTML =
    `<strong>${fmtNum(s.total_researchers)}</strong> scholars &middot; ` +
    `<strong>${fmtNum(s.total_publications)}</strong> works &middot; PL / DE / FR`;
}

function populateFilterDropdowns() {
  const s = state.stats;
  if (!s) return;

  const instSel = document.getElementById("dir-institution");
  instSel.innerHTML = `<option value="">All Institutions (9)</option>` +
    s.institutions.map(i =>
      `<option value="${escapeHtml(i.short_name)}">${escapeHtml(i.country)} · ${escapeHtml(i.short_name)} (${i.count})</option>`
    ).join("");

  const domOptions = s.domains.map(d =>
    `<option value="${escapeHtml(d.name)}">${escapeHtml(d.name)} (${d.count})</option>`
  ).join("");

  document.getElementById("dir-domain").innerHTML = `<option value="">All Domains (9)</option>` + domOptions;
  document.getElementById("match-target-domain").innerHTML = `<option value="">Any domain</option>` + domOptions;
}

/* ==========================================================================
   VIEW 1: DIRECTORY
   ========================================================================== */

function setCountryFilter(countryCode) {
  state.filters.country = countryCode;
  document.querySelectorAll("#dir-country-seg button").forEach(b => {
    b.classList.toggle("active", b.dataset.country === countryCode);
  });
  fetchFilteredDirectory();
}

function resetDirectoryFilters() {
  state.filters = { q: "", country: "", affiliation: "", domain: "", sort: "cited" };
  document.getElementById("dir-search").value = "";
  document.getElementById("dir-institution").value = "";
  document.getElementById("dir-domain").value = "";
  document.getElementById("dir-sort").value = "cited";
  document.querySelectorAll("#dir-country-seg button").forEach(b => {
    b.classList.toggle("active", b.dataset.country === "");
  });
  fetchFilteredDirectory();
}

function filterDirectoryBySkill(skill) {
  state.filters.q = skill;
  document.getElementById("dir-search").value = skill;
  switchView("directory");
  fetchFilteredDirectory();
  showToast(`Filtered by "${skill}"`);
}

function filterDirectoryByInstitution(shortName) {
  resetDirectoryFilters();
  state.filters.affiliation = shortName;
  document.getElementById("dir-institution").value = shortName;
  switchView("directory");
  fetchFilteredDirectory();
}

function filterDirectoryByDomain(domainName) {
  resetDirectoryFilters();
  state.filters.domain = domainName;
  document.getElementById("dir-domain").value = domainName;
  switchView("directory");
  fetchFilteredDirectory();
}

async function fetchFilteredDirectory() {
  const params = new URLSearchParams();
  if (state.filters.q) params.set("q", state.filters.q);
  if (state.filters.country) params.set("country", state.filters.country);
  if (state.filters.affiliation) params.set("affiliation", state.filters.affiliation);
  if (state.filters.domain) params.set("domain", state.filters.domain);
  if (state.filters.sort) params.set("sort", state.filters.sort);

  const data = await fetch(`/api/researchers?${params.toString()}`).then(r => r.json());
  state.filtered = data.results || [];
  state.page = 1;
  renderDirectoryList();

  if (state.filtered.length && !state.filtered.some(r => r.openalex_id === state.activeId)) {
    selectDossier(state.filtered[0].openalex_id);
  }
}

function renderDirectoryList() {
  const listEl = document.getElementById("dir-list");
  const total = state.filtered.length;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  state.page = Math.min(state.page, totalPages);

  document.getElementById("dir-result-summary").textContent = `${fmtNum(total)}`;
  document.getElementById("dir-page-info").textContent = `${state.page} / ${totalPages}`;
  document.getElementById("dir-prev-btn").disabled = state.page <= 1;
  document.getElementById("dir-next-btn").disabled = state.page >= totalPages;

  if (!total) {
    listEl.innerHTML = `<div class="empty"><p>No matching researchers.</p><button class="btn btn-xs" onclick="resetDirectoryFilters()">Reset filters</button></div>`;
    return;
  }

  const start = (state.page - 1) * PAGE_SIZE;
  const slice = state.filtered.slice(start, start + PAGE_SIZE);

  listEl.innerHTML = slice.map(r => {
    const selected = r.openalex_id === state.activeId;
    return `
      <div class="scholar-row ${selected ? "selected" : ""}" role="option" aria-selected="${selected}"
           onclick="selectDossier('${escapeHtml(r.openalex_id)}')">
        <div class="scholar-row-top">
          <span class="scholar-name">${escapeHtml(r.name)}</span>
          ${countryBadge(r.country, r.affiliation)}
        </div>
        <div class="scholar-field">${escapeHtml(r.field || r.primary_domain)}</div>
        <div class="scholar-stats">
          <span>h-index ${r.h_index} &middot; ${fmtNum(r.cited_by_count)} cites</span>
          <span>${r.publications_count} pubs</span>
        </div>
      </div>
    `;
  }).join("");
}

function changePage(delta) {
  const totalPages = Math.max(1, Math.ceil(state.filtered.length / PAGE_SIZE));
  const next = state.page + delta;
  if (next >= 1 && next <= totalPages) {
    state.page = next;
    renderDirectoryList();
    document.getElementById("dir-list").scrollTop = 0;
  }
}

async function jumpToDossier(authorId) {
  if (state.view !== "directory") switchView("directory");
  await selectDossier(authorId);
}

async function selectDossier(authorId) {
  state.activeId = authorId;
  renderDirectoryList();

  try {
    const r = await fetch(`/api/researchers/${encodeURIComponent(authorId)}`).then(res => res.json());
    if (r.error) return;
    state.activeDossier = r;
    renderDossier(r);
  } catch (err) {
    document.getElementById("dir-dossier").innerHTML = `<div class="empty"><p>Could not load profile.</p></div>`;
  }
}

function renderDossier(r) {
  const inTeam = state.consortium.some(c => c.openalex_id === r.openalex_id);
  const pubs = r.publications || [];
  const abstractsCnt = pubs.filter(p => p.abstract).length;
  const coauthors = (r.coauthors || []).slice(0, 10);
  const countryFull = COUNTRY_NAMES[r.country] || r.country;

  const orcidLink = r.orcid
    ? `<a href="${escapeHtml(r.orcid)}" target="_blank" rel="noopener">ORCID ${escapeHtml(r.orcid.replace("https://orcid.org/", ""))} &nearr;</a>`
    : `<span>ORCID unavailable</span>`;

  const openalexLink = `<a href="https://openalex.org/${escapeHtml(r.openalex_id)}" target="_blank" rel="noopener">OpenAlex ${escapeHtml(r.openalex_id)} &nearr;</a>`;

  const compsHtml = (r.competencies || []).map(c =>
    `<button class="chip chip-btn" onclick="filterDirectoryBySkill('${escapeHtml(c)}')">${escapeHtml(c)}</button>`
  ).join("");

  const pubsHtml = pubs.map(p => {
    const title = cleanDisplayTitle(p.title);
    const doi = p.doi ? (p.doi.startsWith("http") ? p.doi : `https://doi.org/${p.doi}`) : "";
    return `
      <div class="pub-row">
        <div class="pub-head">
          <div class="pub-title">${escapeHtml(title)}</div>
          <span class="pub-year">${escapeHtml(p.publication_year || "n.d.")}</span>
        </div>
        ${p.abstract ? `<p class="pub-abs">${escapeHtml(p.abstract)}</p>` : ""}
        ${doi ? `<div class="pub-foot"><span></span><a class="doi-link" href="${escapeHtml(doi)}" target="_blank" rel="noopener">DOI &nearr;</a></div>` : ""}
      </div>
    `;
  }).join("");

  document.getElementById("dir-dossier").innerHTML = `
    <div class="dossier-head">
      <div class="dossier-title-row">
        <div>
          <h2 class="dossier-name">${escapeHtml(r.name)}</h2>
          <div class="dossier-affil">
            ${countryBadge(r.country, countryFull)}
            <span>${escapeHtml(r.affiliation_full || r.affiliation)}</span>
            ${r.city ? `<span style="color:var(--ink-muted);">&middot; ${escapeHtml(r.city)}</span>` : ""}
          </div>
          <div class="dossier-links">
            ${openalexLink}
            ${orcidLink}
          </div>
        </div>
      </div>

      <div class="dossier-actions">
        <button class="btn btn-primary" onclick="openMatchmakerFor('${escapeHtml(r.openalex_id)}', 'complementarity')">
          Find Partners &rarr;
        </button>
        <button class="btn" onclick="autoAssembleConsortium('${escapeHtml(r.openalex_id)}')">
          Build PL–DE–FR Team
        </button>
        <button class="btn ${inTeam ? "btn-selected" : ""}" onclick="toggleConsortiumById('${escapeHtml(r.openalex_id)}')">
          ${inTeam ? "&#10003; In Consortium" : "+ Add to Consortium"}
        </button>
      </div>
    </div>

    <div class="metric-bar">
      <div class="metric-cell">
        <div class="metric-val">${fmtNum(r.cited_by_count)}</div>
        <div class="metric-lbl">Citations</div>
      </div>
      <div class="metric-cell">
        <div class="metric-val">${r.h_index || 0}</div>
        <div class="metric-lbl">h-index</div>
      </div>
      <div class="metric-cell">
        <div class="metric-val">${fmtNum(r.works_count)}</div>
        <div class="metric-lbl">Total works</div>
      </div>
      <div class="metric-cell">
        <div class="metric-val">${abstractsCnt} / ${pubs.length}</div>
        <div class="metric-lbl">Indexed abstracts</div>
      </div>
    </div>

    <div class="dossier-body">
      <div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
          <h3 class="sec-label" style="margin:0;">Profile Summary</h3>
          <button id="btn-llm-profile" class="btn btn-xs" onclick="synthesizeProfileWithLlm('${escapeHtml(r.openalex_id)}')">
            ${state.profileLlmCache[r.openalex_id] ? "Regenerate AI Portrait" : "Synthesize with LLM"}
          </button>
        </div>
        <p class="prose">${escapeHtml(r.profile_summary || "")}</p>
        <div id="profile-llm-slot">${state.profileLlmCache[r.openalex_id] ? renderProfileLlmCard(state.profileLlmCache[r.openalex_id]) : ""}</div>
      </div>

      <div>
        <h3 class="sec-label">Research Competencies</h3>
        <div class="chip-row">${compsHtml || `<span class="chip">${escapeHtml(r.field || "")}</span>`}</div>
      </div>

      ${coauthors.length ? `
        <div>
          <h3 class="sec-label">Co-Authors (${(r.coauthors || []).length})</h3>
          <div class="chip-row">
            ${coauthors.map(ca => `<span class="chip">${escapeHtml(ca)}</span>`).join("")}
            ${(r.coauthors || []).length > 10 ? `<span class="chip">+${r.coauthors.length - 10} more</span>` : ""}
          </div>
        </div>
      ` : ""}

      <div>
        <h3 class="sec-label">Publications &amp; Abstracts (${pubs.length})</h3>
        <div class="pub-stack">${pubsHtml || `<p class="prose">No publications available.</p>`}</div>
      </div>
    </div>
  `;
}

/* ==========================================================================
   VIEW 2: MATCHMAKER + RAG
   ========================================================================== */

function openMatchmakerFor(authorId, mode = "complementarity") {
  const scholar = state.catalogAll.find(r => r.openalex_id === authorId) || state.activeDossier;
  if (!scholar) return;
  state.matchSource = scholar;
  state.matchMode = mode;
  state.ragOpen = {};
  switchView("matchmaker");
}

function renderMatchAnchor() {
  const r = state.matchSource;
  const el = document.getElementById("match-anchor-info");
  if (!r) {
    el.innerHTML = `<h2>Select a researcher</h2><div class="match-anchor-sub">Use the switcher on the right to choose an anchor scholar.</div>`;
    return;
  }
  el.innerHTML = `
    <h2>${escapeHtml(r.name)}</h2>
    <div class="match-anchor-sub">
      ${countryBadge(r.country, r.affiliation)}
      <span>${escapeHtml(r.primary_domain)} &middot; ${escapeHtml(r.field || "")}</span>
      <span class="mono">h-index ${r.h_index || 0}</span>
    </div>
  `;
}

function setMatchMode(mode) {
  state.matchMode = mode;
  state.ragOpen = {};
  updateModeButtons();
  loadMatchmaker();
}

function updateModeButtons() {
  document.getElementById("mode-btn-similarity").classList.toggle("active", state.matchMode === "similarity");
  document.getElementById("mode-btn-complementarity").classList.toggle("active", state.matchMode === "complementarity");
  document.getElementById("mode-btn-compare").classList.toggle("active", state.matchMode === "compare");
}

async function loadMatchmaker() {
  const container = document.getElementById("match-results-container");
  if (!state.matchSource) {
    container.innerHTML = `<div class="panel empty"><h3>No anchor researcher</h3><p>Select a scholar using the switcher above.</p></div>`;
    return;
  }

  container.innerHTML = `<div class="panel empty"><p>Calculating matches...</p></div>`;

  const foreignOnly = document.getElementById("match-foreign-only").checked;
  const targetCountry = document.getElementById("match-target-country").value;
  const targetDomain = document.getElementById("match-target-domain").value;
  const topK = document.getElementById("match-top-k").value;

  const params = new URLSearchParams({
    source_id: state.matchSource.openalex_id,
    mode: state.matchMode,
    different_country: String(foreignOnly),
    top_k: state.matchMode === "compare" ? "5" : topK,
  });
  if (targetCountry) params.set("country", targetCountry);
  if (targetDomain) params.set("domain", targetDomain);

  try {
    const data = await fetch(`/api/recommendations?${params.toString()}`).then(r => r.json());

    if (state.matchMode === "compare") {
      const simCards = (data.similarity || []).map((item, i) => renderMatchCard(item, i + 1, "similarity")).join("");
      const compCards = (data.complementarity || []).map((item, i) => renderMatchCard(item, i + 1, "complementarity")).join("");

      container.innerHTML = `
        <div class="compare-cols">
          <div>
            <div class="col-caption">
              <span>Topic Similarity (Domain Peers)</span>
              <span class="mono">${(data.similarity || []).length}</span>
            </div>
            <div class="match-list">${simCards || `<div class="panel empty"><p>No peer matches.</p></div>`}</div>
          </div>
          <div>
            <div class="col-caption">
              <span>Skill Complementarity (Interdisciplinary)</span>
              <span class="mono">${(data.complementarity || []).length}</span>
            </div>
            <div class="match-list">${compCards || `<div class="panel empty"><p>No complementary matches.</p></div>`}</div>
          </div>
        </div>
      `;
    } else {
      const list = data.results || [];
      if (!list.length) {
        container.innerHTML = `<div class="panel empty"><h3>No matches found</h3><p>Try widening the country or domain filter.</p></div>`;
        return;
      }
      container.innerHTML = `<div class="match-list">${list.map((item, i) => renderMatchCard(item, i + 1, state.matchMode)).join("")}</div>`;
    }
  } catch (err) {
    container.innerHTML = `<div class="panel empty"><p>Error loading recommendations.</p></div>`;
  }
}

function renderMatchCard(item, rank, cardMode) {
  const p = item.researcher;
  const pct = (item.score * 100).toFixed(1);
  const bd = item.score_breakdown || {};
  const inTeam = state.consortium.some(c => c.openalex_id === p.openalex_id);
  const ragKey = `${state.matchSource.openalex_id}_${p.openalex_id}_${cardMode}`;
  const isRagOpen = Boolean(state.ragOpen[ragKey]);
  const rankStr = String(rank).padStart(2, "0");

  const cosineVal = (bd.semantic_cosine !== undefined ? bd.semantic_cosine : (item.similarity_score ?? item.similarity_baseline ?? 0)).toFixed(3);

  let metricsLine = "";
  if (cardMode === "similarity") {
    const jac = Math.round(((bd.topic_jaccard || 0) * 0.6 + (bd.competency_jaccard || 0) * 0.4) * 100);
    const fld = Math.round((bd.discipline_alignment || 0) * 100);
    metricsLine = `
      <span>Cosine <strong>${cosineVal}</strong></span>
      <span>Topic overlap <strong>${jac}%</strong></span>
      <span>Discipline match <strong>${fld}%</strong></span>
    `;
  } else {
    const syn = Math.round((bd.domain_synergy || item.synergy_weight || 0) * 100);
    const brg = Math.round((bd.methodological_bridge || 0) * 100);
    const nov = Math.round((bd.novel_skill_ratio || 0) * 100);
    metricsLine = `
      <span>Domain synergy <strong>${syn}%</strong></span>
      <span>Method bridge <strong>${brg}%</strong></span>
      <span>Novel skills <strong>${nov}%</strong></span>
    `;
  }

  const tags = cardMode === "similarity"
    ? (item.shared_competencies && item.shared_competencies.length ? item.shared_competencies : item.shared_topics || [])
    : (item.partner_unique_skills || []);

  return `
    <article class="match-item" id="match-card-${escapeHtml(ragKey)}">
      <div class="match-top">
        <div class="match-who">
          <span class="rank-idx">${rankStr}</span>
          <div>
            <span class="match-name" onclick="jumpToDossier('${escapeHtml(p.openalex_id)}')">${escapeHtml(p.name)}</span>
            <div class="match-meta">
              ${countryBadge(p.country, p.affiliation)}
              <span>${escapeHtml(p.primary_domain)} (${escapeHtml(p.field || "")})</span>
              <span class="mono">h-index ${p.h_index || 0}</span>
            </div>
          </div>
        </div>
        <div class="score-block">
          <div class="score-main">${pct}%</div>
          <div class="score-sub">cos ${cosineVal}</div>
        </div>
      </div>

      <div class="metric-inline">${metricsLine}</div>
      <p class="match-note">${escapeHtml(item.rationale || "")}</p>

      <div class="match-foot">
        <div class="chip-row">
          ${tags.slice(0, 4).map(t => `<span class="chip">${escapeHtml(t)}</span>`).join("")}
        </div>
        <div class="match-btns">
          <button class="btn btn-sm ${isRagOpen ? "btn-active" : ""}" onclick="toggleRagExplanation('${escapeHtml(p.openalex_id)}', '${cardMode}')">
            ${isRagOpen ? "Hide RAG Evidence" : "Explain (RAG)"}
          </button>
          <button class="btn btn-sm ${inTeam ? "btn-selected" : ""}" onclick="toggleConsortiumById('${escapeHtml(p.openalex_id)}')">
            ${inTeam ? "&#10003; Team" : "+ Team"}
          </button>
          <button class="btn btn-ghost btn-sm" onclick="pairInProposal('${escapeHtml(p.openalex_id)}')">Proposal &rarr;</button>
        </div>
      </div>

      <div id="rag-slot-${escapeHtml(ragKey)}">${isRagOpen && state.ragCache[ragKey] ? renderRagPanel(state.ragCache[ragKey], ragKey, p.openalex_id, cardMode) : ""}</div>
    </article>
  `;
}

async function toggleRagExplanation(targetId, cardMode, forceRegenerate = false) {
  if (!state.matchSource) return;
  const ragKey = `${state.matchSource.openalex_id}_${targetId}_${cardMode}`;
  const slot = document.getElementById(`rag-slot-${ragKey}`);
  const card = document.getElementById(`match-card-${ragKey}`);

  if (!forceRegenerate && state.ragOpen[ragKey]) {
    state.ragOpen[ragKey] = false;
    if (slot) slot.innerHTML = "";
    const btn = card && card.querySelector(".match-btns button");
    if (btn) { btn.textContent = "Explain (RAG)"; btn.classList.remove("btn-active"); }
    return;
  }

  state.ragOpen[ragKey] = true;
  const llmActive = state.llmStatus && state.llmStatus.enabled;
  const loadMsg = llmActive
    ? `Retrieving OpenAlex abstracts & generating RAG rationale via ${escapeHtml(state.llmStatus.active_provider_label)} (${escapeHtml(state.llmStatus.active_model)})...`
    : "Retrieving publication evidence...";

  if (slot) slot.innerHTML = `<div class="rag-box"><span style="font-size:0.82rem;color:var(--ink-muted);">${loadMsg}</span></div>`;

  if (forceRegenerate || !state.ragCache[ragKey]) {
    const res = await fetch("/api/explain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_id: state.matchSource.openalex_id,
        target_id: targetId,
        mode: cardMode,
        use_llm: true,
      }),
    }).then(r => r.json());
    state.ragCache[ragKey] = res;
  }

  if (slot) slot.innerHTML = renderRagPanel(state.ragCache[ragKey], ragKey, targetId, cardMode);
  const btn = card && card.querySelector(".match-btns button");
  if (btn) { btn.textContent = "Hide RAG Evidence"; btn.classList.add("btn-active"); }
}

function toggleRagContext(ragKey) {
  state.ragCtxOpen[ragKey] = !state.ragCtxOpen[ragKey];
  const pre = document.getElementById(`rag-ctx-${ragKey}`);
  const btn = document.getElementById(`rag-ctx-btn-${ragKey}`);
  if (pre) pre.style.display = state.ragCtxOpen[ragKey] ? "block" : "none";
  if (btn) btn.textContent = state.ragCtxOpen[ragKey] ? "Hide RAG Context" : "Inspect RAG Context";
}

function renderRagPanel(exp, ragKey, targetId, cardMode) {
  if (!exp || exp.error) return `<div class="rag-box">Unable to generate explanation.</div>`;
  const pa = exp.researcher_a.cited_publication || {};
  const pb = exp.researcher_b.cited_publication || {};
  const doiA = pa.doi ? (pa.doi.startsWith("http") ? pa.doi : `https://doi.org/${pa.doi}`) : "";
  const doiB = pb.doi ? (pb.doi.startsWith("http") ? pb.doi : `https://doi.org/${pb.doi}`) : "";
  const latencyStr = exp.latency_ms ? ` · ${exp.latency_ms} ms` : "";
  const ctxOpen = Boolean(state.ragCtxOpen[ragKey]);

  return `
    <div class="rag-box">
      <div class="rag-head" style="flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <strong>${escapeHtml(exp.mode)}</strong>
          <span class="mono" style="color:${exp.used_llm ? "var(--success)" : "var(--ink-muted)"};font-size:0.74rem;">
            ${escapeHtml(exp.engine || "RAG")}${latencyStr}
          </span>
          ${!exp.used_llm ? `<button class="inline-link" style="font-size:0.75rem;" onclick="openLlmModal()">Connect live LLM</button>` : ""}
        </div>
        <div style="display:flex;gap:6px;">
          ${exp.rag_context_preview ? `<button id="rag-ctx-btn-${escapeHtml(ragKey)}" class="btn btn-xs" onclick="toggleRagContext('${escapeHtml(ragKey)}')">${ctxOpen ? "Hide RAG Context" : "Inspect RAG Context"}</button>` : ""}
          <button class="btn btn-xs" onclick="toggleRagExplanation('${escapeHtml(targetId)}', '${escapeHtml(cardMode)}', true)">Regenerate</button>
        </div>
      </div>

      ${exp.fallback_reason ? `<div style="font-size:0.76rem;color:#991b1b;margin-bottom:8px;">LLM fallback triggered (${escapeHtml(exp.fallback_reason)}).</div>` : ""}

      <p class="rag-text">${escapeHtml(exp.detailed_explanation)}</p>

      <div class="rag-cites">
        <div class="rag-cite">
          <div class="rag-cite-who">${escapeHtml(exp.researcher_a.name)} (${escapeHtml(pa.year)})</div>
          <div class="rag-cite-title">${escapeHtml(cleanDisplayTitle(pa.title))}</div>
          ${pa.abstract_excerpt ? `<div class="rag-cite-quote">"${escapeHtml(pa.abstract_excerpt)}"</div>` : ""}
          ${doiA ? `<div style="margin-top:5px;"><a class="doi-link" href="${escapeHtml(doiA)}" target="_blank" rel="noopener">DOI &nearr;</a></div>` : ""}
        </div>
        <div class="rag-cite">
          <div class="rag-cite-who">${escapeHtml(exp.researcher_b.name)} (${escapeHtml(pb.year)})</div>
          <div class="rag-cite-title">${escapeHtml(cleanDisplayTitle(pb.title))}</div>
          ${pb.abstract_excerpt ? `<div class="rag-cite-quote">"${escapeHtml(pb.abstract_excerpt)}"</div>` : ""}
          ${doiB ? `<div style="margin-top:5px;"><a class="doi-link" href="${escapeHtml(doiB)}" target="_blank" rel="noopener">DOI &nearr;</a></div>` : ""}
        </div>
      </div>

      ${(exp.shared_keywords && exp.shared_keywords.length) ? `
        <div class="chip-row" style="align-items:center;">
          <span style="font-size:0.74rem;color:var(--ink-muted);margin-right:2px;">Bridge terms:</span>
          ${exp.shared_keywords.map(k => `<span class="chip chip-accent">${escapeHtml(k)}</span>`).join("")}
        </div>
      ` : ""}

      ${exp.rag_context_preview ? `
        <pre id="rag-ctx-${escapeHtml(ragKey)}" class="rag-context-pre" style="display:${ctxOpen ? "block" : "none"};">${escapeHtml(exp.rag_context_preview)}</pre>
      ` : ""}
    </div>
  `;
}

/* ==========================================================================
   VIEW 3: PROPOSALS
   ========================================================================== */

function toggleConsortiumById(authorId) {
  const idx = state.consortium.findIndex(c => c.openalex_id === authorId);
  if (idx >= 0) {
    const removed = state.consortium.splice(idx, 1)[0];
    showToast(`Removed ${removed.name}`);
  } else {
    const scholar = state.catalogAll.find(r => r.openalex_id === authorId) ||
                    (state.activeDossier && state.activeDossier.openalex_id === authorId ? state.activeDossier : null);
    if (!scholar) return;
    if (state.consortium.length >= 3) {
      showToast("Maximum 3 researchers per consortium.");
      return;
    }
    state.consortium.push(scholar);
    showToast(`Added ${scholar.name} (${state.consortium.length}/3)`);
  }
  syncConsortiumUI();
}

function addToConsortium(scholar) {
  if (state.consortium.some(c => c.openalex_id === scholar.openalex_id)) {
    showToast(`${scholar.name} is already selected.`);
    return;
  }
  if (state.consortium.length >= 3) {
    showToast("Maximum 3 researchers per consortium.");
    return;
  }
  state.consortium.push(scholar);
  showToast(`Added ${scholar.name}`);
  syncConsortiumUI();
}

function removeFromConsortium(authorId) {
  state.consortium = state.consortium.filter(c => c.openalex_id !== authorId);
  syncConsortiumUI();
}

function clearConsortium() {
  state.consortium = [];
  state.proposal = null;
  syncConsortiumUI();
  document.getElementById("proposal-preview").innerHTML = `
    <div class="empty">
      <h3>No proposal generated yet</h3>
      <p>Select 2–3 researchers on the left or auto-assemble a trilateral Poland–Germany–France consortium.</p>
      <button class="btn btn-primary btn-sm" onclick="autoAssembleAndGenerate()">Auto-pick PL–DE–FR &amp; Generate</button>
    </div>
  `;
}

function pairInProposal(partnerId) {
  const src = state.matchSource;
  const partner = state.catalogAll.find(r => r.openalex_id === partnerId);
  if (!src || !partner) return;
  state.consortium = [src, partner];
  state.proposal = null;
  syncConsortiumUI();
  switchView("proposals");
  generateProposal();
}

async function autoAssembleConsortium(anchorId) {
  const qs = anchorId ? `?anchor_id=${encodeURIComponent(anchorId)}` : "";
  const data = await fetch(`/api/auto-consortium${qs}`).then(r => r.json());
  if (data.consortium && data.consortium.length >= 2) {
    state.consortium = data.consortium;
    state.proposal = null;
    syncConsortiumUI();
    switchView("proposals");
    showToast("Assembled PL–DE–FR consortium.");
  }
}

async function autoAssembleAndGenerate() {
  await autoAssembleConsortium(state.activeId || null);
  await generateProposal();
}

function syncConsortiumUI() {
  renderConsortiumSidebar();
  updateConsortiumDock();
  if (state.activeDossier && state.view === "directory") renderDossier(state.activeDossier);
  if (state.view === "matchmaker" && state.matchSource) loadMatchmaker();
}

function updateConsortiumDock() {
  const dock = document.getElementById("consortium-dock");
  const badge = document.getElementById("nav-consortium-badge");
  const count = state.consortium.length;

  badge.textContent = String(count);
  badge.style.display = count > 0 ? "inline-block" : "none";

  if (count > 0 && state.view !== "proposals") {
    document.getElementById("dock-members").innerHTML = state.consortium.map(c => `
      <span class="dock-chip">
        ${escapeHtml(c.country)} ${escapeHtml(c.name)}
        <button aria-label="Remove ${escapeHtml(c.name)}" onclick="removeFromConsortium('${escapeHtml(c.openalex_id)}')">&times;</button>
      </span>
    `).join("");
    dock.classList.add("visible");
  } else {
    dock.classList.remove("visible");
  }
}

function renderConsortiumSidebar() {
  const slotsEl = document.getElementById("consortium-slots");
  const countries = [...new Set(state.consortium.map(c => c.country))].sort();
  const isComplete = countries.length === 3;

  const statusBox = document.getElementById("triangle-status");
  statusBox.className = "coverage-row" + (isComplete ? " complete" : "");
  statusBox.querySelector("span").textContent = isComplete
    ? "Weimar Triangle complete"
    : `Coverage (${countries.length}/3 countries)`;
  document.getElementById("coverage-codes").textContent = countries.length ? countries.join(" · ") : "—";

  let html = "";
  for (let i = 0; i < 3; i++) {
    const c = state.consortium[i];
    if (c) {
      html += `
        <div class="slot-item">
          <div>
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <strong style="font-size:0.86rem;">${escapeHtml(c.name)}</strong>
              ${countryBadge(c.country, c.affiliation)}
            </div>
            <div style="font-size:0.76rem;color:var(--ink-muted);margin-top:2px;">${escapeHtml(c.field || c.primary_domain)}</div>
          </div>
          <button class="x-btn" title="Remove" onclick="removeFromConsortium('${escapeHtml(c.openalex_id)}')">&times;</button>
        </div>
      `;
    } else {
      html += `<div class="slot-empty">Partner ${i + 1}${i === 2 ? " (optional)" : ""}</div>`;
    }
  }
  slotsEl.innerHTML = html;
  document.getElementById("btn-generate-proposal").disabled = state.consortium.length < 2;
}

async function generateProposal() {
  if (state.consortium.length < 2) {
    showToast("Select at least 2 researchers.");
    return;
  }

  const preview = document.getElementById("proposal-preview");
  const llmActive = state.llmStatus && state.llmStatus.enabled;
  preview.innerHTML = `<div class="empty"><p>${
    llmActive
      ? `Synthesizing full grant proposal via ${escapeHtml(state.llmStatus.active_provider_label)} (${escapeHtml(state.llmStatus.active_model)})...`
      : "Generating proposal..."
  }</p></div>`;

  const focusTopic = document.getElementById("prop-focus-input").value.trim();

  try {
    const prop = await fetch("/api/proposals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        researcher_ids: state.consortium.map(c => c.openalex_id),
        focus_topic: focusTopic,
        use_llm: true,
      }),
    }).then(r => r.json());

    if (prop.error) {
      preview.innerHTML = `<div class="empty"><p>${escapeHtml(prop.error)}</p></div>`;
      return;
    }

    state.proposal = prop;
    renderProposalDocument(prop);
    showToast(prop.used_llm ? `Synthesized ${prop.acronym} with ${prop.provider}` : `Generated ${prop.acronym}`);
  } catch (err) {
    preview.innerHTML = `<div class="empty"><p>Failed to generate proposal.</p></div>`;
  }
}

function renderProposalDocument(p) {
  const rosterRows = (p.consortium || []).map((m, i) => `
    <tr>
      <td class="mono">P${i + 1}</td>
      <td><strong>${escapeHtml(m.name)}</strong></td>
      <td>${countryBadge(m.country, m.affiliation_full || m.affiliation)}</td>
      <td>${escapeHtml(m.field || m.domain)}</td>
      <td class="mono">${m.h_index || 0}</td>
    </tr>
  `).join("");

  const wpsHtml = (p.work_packages || []).map(wp => `
    <div class="wp-box">
      <div class="wp-head">
        <strong>${escapeHtml(wp.wp_id)}</strong>
        <span>${escapeHtml(wp.duration || "M1–M36")}</span>
      </div>
      <div class="wp-title">${escapeHtml(wp.title)}</div>
      <div class="wp-lead">Lead: ${escapeHtml(wp.leader)}</div>
      <ul class="wp-list">${(wp.tasks || []).map(t => `<li>${escapeHtml(t)}</li>`).join("")}</ul>
      ${wp.deliverable ? `<div class="wp-deliv">${escapeHtml(wp.deliverable)}</div>` : ""}
    </div>
  `).join("");

  const roadmapHtml = (p.timeline_milestones || []).map(ms => `
    <div class="roadmap-cell">
      <div class="mono" style="font-size:0.75rem;color:var(--ink-muted);font-weight:600;">${escapeHtml(ms.phase)}</div>
      <div style="font-weight:600;margin:3px 0;">${escapeHtml(ms.title)}</div>
      <p style="margin:0;font-size:0.8rem;color:var(--ink-secondary);">${escapeHtml(ms.details)}</p>
    </div>
  `).join("");

  const eo = p.expected_outcomes || {};
  const methodLabel = p.used_llm
    ? `${p.generation_engine}${p.latency_ms ? ` · ${p.latency_ms} ms` : ""}`
    : (p.generation_engine || "Deterministic Fallback");

  document.getElementById("proposal-preview").innerHTML = `
    <div class="sheet-head">
      <div style="flex:1;min-width:240px;">
        <div class="sheet-acronym">${escapeHtml(p.acronym)}</div>
        <h2 class="sheet-title">${escapeHtml(p.project_title)}</h2>
      </div>
      <div class="no-print" style="display:flex;gap:6px;flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" onclick="downloadProposalMarkdown()">Export .md</button>
        <button class="btn btn-sm" onclick="downloadProposalJson()">JSON</button>
        <button class="btn btn-sm" onclick="copyProposalSummary()">Copy</button>
        <button class="btn btn-ghost btn-sm" onclick="window.print()">Print</button>
      </div>
    </div>

    ${p.fallback_reason ? `<div style="margin-top:12px;font-size:0.78rem;color:#991b1b;">LLM fallback triggered (${escapeHtml(p.fallback_reason)}).</div>` : ""}

    <div class="sheet-meta">
      <div><label>Duration</label><span class="mono">${p.duration_months || 36} months</span></div>
      <div><label>Indicative budget</label><span class="mono">${escapeHtml(p.estimated_budget_eur || "€1.2M – €1.8M")}</span></div>
      <div><label>Countries</label><span class="mono">${(p.countries_covered || []).join(" · ")}</span></div>
      <div>
        <label>Synthesis Engine</label>
        <span style="color:${p.used_llm ? "var(--success)" : "var(--ink-secondary)"};">${escapeHtml(methodLabel)}</span>
      </div>
    </div>

    <div class="sheet-sec">
      <h3>1. Scientific Rationale</h3>
      <p class="prose">${escapeHtml(p.scientific_rationale)}</p>
    </div>

    <div class="sheet-sec">
      <h3>2. Consortium</h3>
      <div class="table-wrap">
        <table class="tbl">
          <thead>
            <tr><th>Role</th><th>Researcher</th><th>Institution</th><th>Discipline</th><th>h-index</th></tr>
          </thead>
          <tbody>${rosterRows}</tbody>
        </table>
      </div>
    </div>

    <div class="sheet-sec">
      <h3>3. Work Packages</h3>
      <div class="wp-grid">${wpsHtml}</div>
    </div>

    <div class="sheet-sec">
      <h3>4. 36-Month Roadmap</h3>
      <div class="roadmap-row">${roadmapHtml}</div>
    </div>

    <div class="sheet-sec">
      <h3>5. Expected Outcomes</h3>
      <div class="outcomes-grid">
        <div class="outcome-cell">
          <h4>Publications</h4>
          <ul>${(eo.publications || []).map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
        </div>
        <div class="outcome-cell">
          <h4>Open Science Artifacts</h4>
          <ul>${(eo.software_and_artifacts || []).map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
        </div>
        <div class="outcome-cell">
          <h4>Target Funding Calls</h4>
          <ul>${(eo.grant_applications || []).map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
        </div>
        <div class="outcome-cell">
          <h4>International Impact</h4>
          <p class="prose" style="font-size:0.82rem;">${escapeHtml(eo.international_impact || "")}</p>
        </div>
      </div>
    </div>
  `;
}

function buildProposalMarkdown(p) {
  const lines = [
    `# ${p.acronym}: ${p.project_title}`,
    "",
    `- **Duration:** ${p.duration_months || 36} months`,
    `- **Indicative Budget:** ${p.estimated_budget_eur || "€1.2M – €1.8M"}`,
    `- **Countries:** ${(p.countries_covered || []).join(", ")}`,
    "",
    "## 1. Scientific Rationale",
    p.scientific_rationale,
    "",
    "## 2. Consortium",
    ...(p.consortium || []).map(m => `- **${m.name}** — ${m.affiliation_full || m.affiliation} (${m.country}), *${m.field}* (h-index: ${m.h_index})`),
    "",
    "## 3. Work Packages",
  ];
  (p.work_packages || []).forEach(wp => {
    lines.push(`### ${wp.wp_id}: ${wp.title} (${wp.duration})`);
    lines.push(`**Lead:** ${wp.leader}`);
    (wp.tasks || []).forEach(t => lines.push(`- ${t}`));
    if (wp.deliverable) lines.push(`- **Deliverable:** ${wp.deliverable}`);
    lines.push("");
  });
  const eo = p.expected_outcomes || {};
  lines.push("## 4. Expected Outcomes");
  (eo.publications || []).forEach(x => lines.push(`- ${x}`));
  (eo.software_and_artifacts || []).forEach(x => lines.push(`- ${x}`));
  (eo.grant_applications || []).forEach(x => lines.push(`- ${x}`));
  lines.push("", eo.international_impact || "");
  return lines.join("\n");
}

function downloadProposalMarkdown() {
  if (!state.proposal) return;
  triggerDownload(`${state.proposal.acronym.toLowerCase()}_proposal.md`, buildProposalMarkdown(state.proposal), "text/markdown");
  showToast("Exported Markdown (.md)");
}

function downloadProposalJson() {
  if (!state.proposal) return;
  triggerDownload(`${state.proposal.acronym.toLowerCase()}_proposal.json`, JSON.stringify(state.proposal, null, 2), "application/json");
  showToast("Exported JSON");
}

function copyProposalSummary() {
  if (!state.proposal) return;
  navigator.clipboard.writeText(buildProposalMarkdown(state.proposal)).then(() => showToast("Copied to clipboard"));
}

function triggerDownload(filename, text, mime) {
  const blob = new Blob([text], { type: mime + ";charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/* ==========================================================================
   VIEW 4: EVALUATION & ANALYTICS
   ========================================================================== */

function renderAnalytics() {
  const s = state.stats;
  const b = state.benchmarks;
  if (!s || !b) return;

  const absPct = Math.round((s.total_abstracts / Math.max(1, s.total_publications)) * 100);

  document.getElementById("analytics-kpis").innerHTML = `
    <div class="panel kpi-box">
      <div class="kpi-big">${fmtNum(s.total_researchers)}</div>
      <div class="kpi-name">Researchers</div>
      <div class="kpi-note">PL ${s.countries.PL || 0} · DE ${s.countries.DE || 0} · FR ${s.countries.FR || 0}</div>
    </div>
    <div class="panel kpi-box">
      <div class="kpi-big">${fmtNum(s.total_publications)}</div>
      <div class="kpi-name">Publications</div>
      <div class="kpi-note">${fmtNum(s.total_abstracts)} abstracts (${absPct}%)</div>
    </div>
    <div class="panel kpi-box">
      <div class="kpi-big">${b.summary.overall.p5}%</div>
      <div class="kpi-name">Precision@5</div>
      <div class="kpi-note">vs. ${b.summary.random_baseline.p5}% random baseline</div>
    </div>
    <div class="panel kpi-box">
      <div class="kpi-big">${b.summary.proposal_avg_score} / 5.0</div>
      <div class="kpi-name">Proposal Rating</div>
      <div class="kpi-note">ORCID verified: ${s.orcid_pct}%</div>
    </div>
  `;

  const maxInst = Math.max(...s.institutions.map(i => i.count), 1);
  document.getElementById("chart-institutions").innerHTML = s.institutions.map(i => `
    <div class="bar-item" onclick="filterDirectoryByInstitution('${escapeHtml(i.short_name)}')">
      <div class="bar-lbl"><span class="c-dot ${escapeHtml(i.country)}" style="margin-right:6px;"></span>${escapeHtml(i.short_name)}</div>
      <div class="bar-track"><div class="bar-fill" style="width:${(i.count / maxInst) * 100}%;"></div></div>
      <div class="bar-num">${i.count}</div>
    </div>
  `).join("");

  const maxDom = Math.max(...s.domains.map(d => d.count), 1);
  document.getElementById("chart-domains").innerHTML = s.domains.map(d => `
    <div class="bar-item" onclick="filterDirectoryByDomain('${escapeHtml(d.name)}')">
      <div class="bar-lbl">${escapeHtml(d.name)}</div>
      <div class="bar-track"><div class="bar-fill muted" style="width:${(d.count / maxDom) * 100}%;"></div></div>
      <div class="bar-num">${d.count}</div>
    </div>
  `).join("");

  const sum = b.summary;
  document.getElementById("benchmark-summary").innerHTML = `
    <div class="bench-cell">
      <div style="font-size:0.75rem;color:var(--ink-muted);">Topic Similarity (12)</div>
      <div class="mono" style="font-size:1.25rem;font-weight:600;margin-top:3px;">${sum.similarity.p5}%</div>
      <div class="mono" style="font-size:0.74rem;color:var(--ink-muted);">P@10 ${sum.similarity.p10}% · MAP ${sum.similarity.map10}%</div>
    </div>
    <div class="bench-cell">
      <div style="font-size:0.75rem;color:var(--ink-muted);">Skill Complementarity (12)</div>
      <div class="mono" style="font-size:1.25rem;font-weight:600;margin-top:3px;">${sum.complementarity.p5}%</div>
      <div class="mono" style="font-size:0.74rem;color:var(--ink-muted);">P@10 ${sum.complementarity.p10}% · MAP ${sum.complementarity.map10}%</div>
    </div>
    <div class="bench-cell">
      <div style="font-size:0.75rem;color:var(--ink-muted);">Combined Mean (24)</div>
      <div class="mono" style="font-size:1.25rem;font-weight:600;margin-top:3px;">${sum.overall.p5}%</div>
      <div class="mono" style="font-size:0.74rem;color:var(--ink-muted);">P@10 ${sum.overall.p10}% · MAP ${sum.overall.map10}%</div>
    </div>
    <div class="bench-cell">
      <div style="font-size:0.75rem;color:var(--ink-muted);">Random Baseline</div>
      <div class="mono" style="font-size:1.25rem;font-weight:600;margin-top:3px;color:var(--ink-muted);">${sum.random_baseline.p5}%</div>
      <div class="mono" style="font-size:0.74rem;color:var(--ink-muted);">+${(sum.overall.p5 - sum.random_baseline.p5).toFixed(1)} pp lift</div>
    </div>
  `;

  renderBenchmarkTable();

  document.getElementById("proposals-eval-tbody").innerHTML = (b.evaluated_proposals || []).map(ep => `
    <tr>
      <td class="mono">${ep.id}</td>
      <td class="mono" style="font-weight:600;">${escapeHtml(ep.acronym)}</td>
      <td class="mono">${ep.coherence.toFixed(1)}</td>
      <td class="mono">${ep.roles.toFixed(1)}</td>
      <td class="mono">${ep.innovation.toFixed(1)}</td>
      <td class="mono">${ep.feasibility.toFixed(1)}</td>
      <td class="mono" style="font-weight:600;">${ep.overall.toFixed(2)} / 5.0</td>
    </tr>
  `).join("");
}

function filterBenchmarks(mode, btnEl) {
  state.benchmarkFilter = mode;
  document.querySelectorAll("#bench-filter-seg button").forEach(b => b.classList.remove("active"));
  if (btnEl) btnEl.classList.add("active");
  renderBenchmarkTable();
}

function renderBenchmarkTable() {
  if (!state.benchmarks) return;
  const rows = (state.benchmarks.scenarios || []).filter(sc =>
    state.benchmarkFilter === "all" || sc.type === state.benchmarkFilter
  );

  document.getElementById("benchmark-tbody").innerHTML = rows.map(sc => `
    <tr>
      <td class="mono">${sc.id}</td>
      <td>
        <div style="font-weight:500;">${escapeHtml(sc.goal)}</div>
        <div style="font-size:0.75rem;color:var(--ink-muted);">${escapeHtml(sc.field)}</div>
      </td>
      <td><span class="chip">${escapeHtml(sc.type)}</span></td>
      <td>
        <div>${escapeHtml(sc.source_name)}</div>
        <div style="font-size:0.75rem;color:var(--ink-muted);">${escapeHtml(sc.source_affil)}</div>
      </td>
      <td class="mono" style="font-weight:600;">${sc.p5.toFixed(0)}%</td>
      <td class="mono">${sc.p10.toFixed(0)}%</td>
      <td class="mono">${sc.map10.toFixed(1)}%</td>
      <td class="mono" style="color:var(--ink-muted);">${sc.p5_random.toFixed(0)}%</td>
      <td>
        ${sc.source_id
          ? `<button class="btn btn-xs" onclick="openMatchmakerFor('${escapeHtml(sc.source_id)}', '${escapeHtml(sc.type)}')">Run &rarr;</button>`
          : ""}
      </td>
    </tr>
  `).join("");
}

/* ==========================================================================
   LLM Configuration Modal & Task 2 LLM Profile Synthesis
   ========================================================================== */

const LLM_PROVIDER_HELP = {
  groq: 'Free tier, no credit card, fast inference (~0.5s). Automatic fallback across Llama 3.3 70B, GPT-OSS 20B & Llama 3.1 8B (100 req/day per model). Get a key at <a href="https://console.groq.com/keys" target="_blank" rel="noopener">console.groq.com/keys &nearr;</a>.',
  gemini: 'Free tier via Google AI Studio (no credit card). Auto-discovers active Flash models. Get a key at <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">aistudio.google.com/apikey &nearr;</a>.',
  openrouter: 'Free community models via <code>openrouter/free</code> auto-router (no credit card). Get a key at <a href="https://openrouter.ai/keys" target="_blank" rel="noopener">openrouter.ai/keys &nearr;</a>.',
  ollama: '100% local, unlimited requests/day, works offline. Install <a href="https://ollama.com" target="_blank" rel="noopener">ollama.com &nearr;</a> and run <code>ollama pull llama3.2</code>.',
  openai: 'Uses OpenAI Chat Completions API (<code>gpt-4o-mini</code>). Get a key at <a href="https://platform.openai.com/api-keys" target="_blank" rel="noopener">platform.openai.com &nearr;</a>.',
  auto: 'Automatically selects the first configured API key (Groq &rarr; Gemini &rarr; OpenRouter &rarr; OpenAI) or a running local Ollama instance.',
};

function renderLlmStatus() {
  const s = state.llmStatus;
  const btn = document.getElementById("llm-status-btn");
  const txt = document.getElementById("llm-status-text");
  const propHint = document.getElementById("prop-llm-hint");

  if (!s || !btn || !txt) return;

  if (s.enabled) {
    btn.classList.add("connected");
    const shortModel = (s.active_model || "").split("/").pop();
    txt.textContent = `LLM: ${s.active_provider_label}${shortModel ? ` (${shortModel})` : ""}`;
    if (propHint) {
      propHint.innerHTML = `Active LLM: <strong>${escapeHtml(s.active_provider_label)}</strong> (<span class="mono">${escapeHtml(shortModel)}</span>)`;
    }
  } else {
    btn.classList.remove("connected");
    txt.textContent = "LLM Setup";
    if (propHint) {
      propHint.innerHTML = `Fallback mode · <button class="inline-link" onclick="openLlmModal()">Connect free LLM</button>`;
    }
  }
}

async function openLlmModal() {
  try {
    state.llmStatus = await fetch("/api/llm/status").then(r => r.json());
    renderLlmStatus();
  } catch (e) {}

  const s = state.llmStatus || {};
  const sel = document.getElementById("llm-provider-select");
  const initialProv = (s.selected_mode && s.selected_mode !== "auto")
    ? s.selected_mode
    : (s.active_provider || "groq");
  sel.value = initialProv;

  document.getElementById("llm-key-input").value = "";
  document.getElementById("llm-model-input").value = s.custom_model || "";
  document.getElementById("llm-ollama-url").value = s.ollama_url || "http://localhost:11434";

  const testBox = document.getElementById("llm-test-result");
  testBox.className = "test-result";
  testBox.textContent = "";

  onLlmProviderChange();
  document.getElementById("llm-modal").classList.add("open");
}

function closeLlmModal() {
  document.getElementById("llm-modal").classList.remove("open");
}

function onLlmProviderChange() {
  const prov = document.getElementById("llm-provider-select").value;
  const s = state.llmStatus || { providers: {} };
  const pInfo = (s.providers && s.providers[prov]) || {};

  document.getElementById("llm-provider-help").innerHTML = LLM_PROVIDER_HELP[prov] || "";

  const keyGroup = document.getElementById("llm-key-group");
  const ollamaGroup = document.getElementById("llm-ollama-group");
  const savedBadge = document.getElementById("llm-key-saved-badge");

  if (prov === "ollama") {
    keyGroup.style.display = "none";
    ollamaGroup.style.display = "block";
    const models = pInfo.models || [];
    document.getElementById("llm-ollama-detected").innerHTML = models.length
      ? `Detected local models: <code>${escapeHtml(models.join(", "))}</code>`
      : `No running Ollama instance detected at this URL yet.`;
  } else if (prov === "auto") {
    keyGroup.style.display = "none";
    ollamaGroup.style.display = "none";
  } else {
    keyGroup.style.display = "block";
    ollamaGroup.style.display = "none";
    if (pInfo.configured) {
      const clearPart = pInfo.masked_key === "Saved locally"
        ? ` · <button class="inline-link" onclick="clearSavedKey('${escapeHtml(prov)}')">Clear</button>`
        : "";
      savedBadge.innerHTML = `${escapeHtml(pInfo.masked_key)}${clearPart}`;
    } else {
      savedBadge.textContent = "Not set";
    }
  }
}

async function clearSavedKey(provider) {
  const updated = await fetch("/api/llm/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ clear_provider: provider }),
  }).then(r => r.json());
  state.llmStatus = updated;
  state.ragCache = {};
  state.profileLlmCache = {};
  renderLlmStatus();
  onLlmProviderChange();
  showToast(`Cleared saved ${provider} key.`);
}

async function testLlmConnection() {
  const prov = document.getElementById("llm-provider-select").value;
  const key = document.getElementById("llm-key-input").value.trim();
  const model = document.getElementById("llm-model-input").value.trim();
  const ollamaUrl = document.getElementById("llm-ollama-url").value.trim();
  const box = document.getElementById("llm-test-result");
  const btn = document.getElementById("btn-llm-test");

  btn.disabled = true;
  btn.textContent = "Testing...";
  box.className = "test-result";
  box.style.display = "block";
  box.textContent = "Sending test prompt...";

  try {
    const res = await fetch("/api/llm/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        provider: prov,
        api_key: key || null,
        model: model || null,
        ollama_url: ollamaUrl || null,
      }),
    }).then(r => r.json());

    if (res.ok) {
      box.className = "test-result ok";
      box.textContent = `Connected: ${res.provider_label} · ${res.model} (${res.latency_ms} ms) — "${res.text}"`;
    } else {
      box.className = "test-result err";
      box.textContent = `Connection failed: ${res.error || "Unknown error"}`;
    }
  } catch (err) {
    box.className = "test-result err";
    box.textContent = "Request failed while testing connection.";
  } finally {
    btn.disabled = false;
    btn.textContent = "Test Connection";
  }
}

async function saveLlmConfig() {
  const prov = document.getElementById("llm-provider-select").value;
  const key = document.getElementById("llm-key-input").value.trim();
  const model = document.getElementById("llm-model-input").value.trim();
  const ollamaUrl = document.getElementById("llm-ollama-url").value.trim();
  const btn = document.getElementById("btn-llm-save");

  btn.disabled = true;
  try {
    const payload = {
      provider: prov,
      model: model,
      ollama_url: ollamaUrl || "http://localhost:11434",
    };
    if (key) payload.api_key = key;

    const updated = await fetch("/api/llm/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then(r => r.json());

    state.llmStatus = updated;
    state.ragCache = {};
    state.profileLlmCache = {};
    renderLlmStatus();
    closeLlmModal();
    showToast(
      updated.enabled
        ? `LLM active: ${updated.active_provider_label} (${updated.active_model})`
        : "LLM settings saved (fallback mode)."
    );
  } finally {
    btn.disabled = false;
  }
}

async function synthesizeProfileWithLlm(authorId) {
  if (!state.llmStatus || !state.llmStatus.enabled) {
    showToast("Connect a free LLM first (Groq, Gemini, or Ollama).");
    openLlmModal();
    return;
  }
  const slot = document.getElementById("profile-llm-slot");
  const btn = document.getElementById("btn-llm-profile");
  if (btn) { btn.disabled = true; btn.textContent = "Synthesizing..."; }
  if (slot) {
    slot.innerHTML = `<div class="llm-card-inset" style="font-size:0.82rem;color:var(--ink-muted);">Analyzing OpenAlex publications via ${escapeHtml(state.llmStatus.active_provider_label)} (${escapeHtml(state.llmStatus.active_model)})...</div>`;
  }

  try {
    const res = await fetch("/api/profile/enhance", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ author_id: authorId }),
    }).then(r => r.json());

    if (!res.ok) {
      if (slot) slot.innerHTML = `<div class="llm-card-inset" style="font-size:0.82rem;color:#991b1b;">${escapeHtml(res.error || "LLM synthesis failed.")}</div>`;
      return;
    }

    state.profileLlmCache[authorId] = res;
    if (slot) slot.innerHTML = renderProfileLlmCard(res);
    showToast(`Profile synthesized (${res.latency_ms} ms)`);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Regenerate AI Portrait"; }
  }
}

function renderProfileLlmCard(res) {
  const strengths = (res.methodological_strengths || []).map(s => `<span class="chip">${escapeHtml(s)}</span>`).join("");
  return `
    <div class="llm-card-inset">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;flex-wrap:wrap;">
        <strong style="font-size:0.8rem;">LLM Research Portrait</strong>
        <span class="mono" style="font-size:0.72rem;color:var(--success);">${escapeHtml(res.provider)} (${escapeHtml(res.model)}) · ${res.latency_ms} ms</span>
      </div>
      <p class="prose" style="font-size:0.86rem;">${escapeHtml(res.executive_bio || "")}</p>
      ${strengths ? `<div class="chip-row" style="margin-top:8px;">${strengths}</div>` : ""}
      ${res.ideal_collaboration_angle ? `<p style="margin:8px 0 0;font-size:0.82rem;color:var(--ink-secondary);"><strong>Collaboration angle:</strong> ${escapeHtml(res.ideal_collaboration_angle)}</p>` : ""}
    </div>
  `;
}

// Close LLM modal on backdrop click or Escape
document.getElementById("llm-modal").addEventListener("click", e => {
  if (e.target.id === "llm-modal") closeLlmModal();
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape") closeLlmModal();
});

initApp();
