/* ==========================================================================
   Weimar Research Hub — Frontend Application Controller (Vanilla JS)
   ========================================================================== */

const PAGE_SIZE = 20;

const state = {
  view: "directory",
  stats: null,
  benchmarks: null,
  benchmarkFilter: "all",

  // Directory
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

  // Matchmaker
  matchSource: null,
  matchMode: "complementarity", // 'similarity' | 'complementarity' | 'compare'
  ragCache: {},
  ragOpen: {},

  // Consortium & Proposal
  consortium: [], // array of researcher objects (max 3)
  proposal: null,
};

const COUNTRY_NAMES = {
  PL: "Poland",
  DE: "Germany",
  FR: "France",
};

/* ==========================================================================
   Utilities
   ========================================================================== */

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

function showToast(message) {
  const stack = document.getElementById("toast-stack");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateY(-6px)";
    el.style.transition = "all 200ms ease";
    setTimeout(() => el.remove(), 220);
  }, 2600);
}

function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

/* ==========================================================================
   Initialization & Navigation
   ========================================================================== */

async function initApp() {
  bindInputs();

  try {
    const [statsRes, benchRes, allRes] = await Promise.all([
      fetch("/api/stats").then(r => r.json()),
      fetch("/api/benchmarks").then(r => r.json()),
      fetch("/api/researchers?sort=cited").then(r => r.json()),
    ]);

    state.stats = statsRes;
    state.benchmarks = benchRes;
    state.catalogAll = allRes.results || [];
    state.filtered = state.catalogAll;

    renderHeaderPulse();
    populateFilterDropdowns();
    renderSpotlightStrip();
    renderDirectoryList();
    renderAnalytics();
    renderConsortiumSidebar();
    updateConsortiumDock();

    // Auto-select Prof. Radosław Klimek if present, else top scholar
    const defaultScholar =
      state.catalogAll.find(r => r.name === "Radosław Klimek") || state.catalogAll[0];
    if (defaultScholar) {
      await selectDossier(defaultScholar.openalex_id);
      state.matchSource = defaultScholar;
      renderMatchAnchor();
    }
  } catch (err) {
    console.error("Initialization error:", err);
    showToast("Failed to load initial dataset.");
  }
}

function bindInputs() {
  const searchEl = document.getElementById("dir-search");
  searchEl.addEventListener("input", debounce(() => {
    state.filters.q = searchEl.value.trim();
    fetchFilteredDirectory();
  }, 160));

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

  // Keyboard shortcut: "/" focuses directory search
  document.addEventListener("keydown", e => {
    if (e.key === "/" && document.activeElement.tagName !== "INPUT" && document.activeElement.tagName !== "TEXTAREA") {
      e.preventDefault();
      if (state.view !== "directory") switchView("directory");
      searchEl.focus();
    } else if (e.key === "Escape") {
      document.querySelectorAll(".autocomplete-menu").forEach(m => m.classList.remove("open"));
    }
  });

  // Autocomplete for Matchmaker anchor switcher
  setupAutocomplete("match-switch-input", "match-switch-menu", researcher => {
    state.matchSource = researcher;
    state.ragOpen = {};
    renderMatchAnchor();
    loadMatchmaker();
  });

  // Autocomplete for Proposal Builder manual scholar add
  setupAutocomplete("prop-add-input", "prop-add-menu", researcher => {
    addToConsortium(researcher);
  });

  // Close autocomplete when clicking outside
  document.addEventListener("click", e => {
    if (!e.target.closest(".quick-switch-wrap")) {
      document.querySelectorAll(".autocomplete-menu").forEach(m => m.classList.remove("open"));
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
      menu.innerHTML = `<div class="autocomplete-item" style="color:var(--ink-muted);cursor:default;">No matching scholars</div>`;
    } else {
      menu.innerHTML = list.map(r => `
        <div class="autocomplete-item" data-id="${escapeHtml(r.openalex_id)}">
          <div>
            <strong>${escapeHtml(r.name)}</strong>
            <div style="font-size:0.74rem;color:var(--ink-muted);">${escapeHtml(r.field || r.primary_domain)}</div>
          </div>
          <span class="country-badge country-${escapeHtml(r.country)}">${escapeHtml(r.country)} &middot; ${escapeHtml(r.affiliation)}</span>
        </div>
      `).join("");

      menu.querySelectorAll(".autocomplete-item[data-id]").forEach(el => {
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
    if (!state.matchSource && state.activeDossier) {
      state.matchSource = state.activeDossier;
    }
    renderMatchAnchor();
    updateModeButtons();
    loadMatchmaker();
  } else if (viewName === "proposals") {
    renderConsortiumSidebar();
  }

  updateConsortiumDock();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderHeaderPulse() {
  if (!state.stats) return;
  const s = state.stats;
  document.getElementById("header-pulse").innerHTML =
    `<strong>${fmtNum(s.total_researchers)}</strong> Scholars &middot; ` +
    `PL <strong>${s.countries.PL || 0}</strong> &middot; ` +
    `DE <strong>${s.countries.DE || 0}</strong> &middot; ` +
    `FR <strong>${s.countries.FR || 0}</strong> &middot; ` +
    `<strong>${fmtNum(s.total_publications)}</strong> Papers`;
}

function populateFilterDropdowns() {
  const s = state.stats;
  if (!s) return;

  const instSel = document.getElementById("dir-institution");
  instSel.innerHTML = `<option value="">All 9 Institutions</option>` +
    s.institutions.map(i =>
      `<option value="${escapeHtml(i.short_name)}">[${escapeHtml(i.country)}] ${escapeHtml(i.full_name)} (${i.count})</option>`
    ).join("");

  const domOptions = s.domains.map(d =>
    `<option value="${escapeHtml(d.name)}">${escapeHtml(d.name)} (${d.count})</option>`
  ).join("");

  document.getElementById("dir-domain").innerHTML = `<option value="">All Scientific Domains</option>` + domOptions;
  document.getElementById("match-target-domain").innerHTML = `<option value="">Any Target Domain</option>` + domOptions;
}

function renderSpotlightStrip() {
  const strip = document.getElementById("spotlight-strip");
  const featured = (state.stats && state.stats.featured_researchers) || [];
  if (!featured.length) {
    strip.style.display = "none";
    return;
  }
  strip.innerHTML = `<span class="spotlight-label">Spotlight Scholars:</span>` +
    featured.map(f => `
      <button class="spotlight-chip" onclick="jumpToDossier('${escapeHtml(f.openalex_id)}')">
        <span class="country-badge country-${escapeHtml(f.country)}" style="padding:1px 5px;font-size:0.66rem;">${escapeHtml(f.country)}</span>
        <strong>${escapeHtml(f.name)}</strong>
        <span style="color:var(--ink-muted);">(${escapeHtml(f.affiliation)})</span>
      </button>
    `).join("");
}

/* ==========================================================================
   View 1: Directory Logic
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
  showToast(`Filtered directory by "${skill}"`);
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

  document.getElementById("dir-result-summary").textContent =
    `${fmtNum(total)} scholar${total === 1 ? "" : "s"} matching criteria`;
  document.getElementById("dir-page-info").textContent = `Page ${state.page} / ${totalPages}`;
  document.getElementById("dir-prev-btn").disabled = state.page <= 1;
  document.getElementById("dir-next-btn").disabled = state.page >= totalPages;

  if (!total) {
    listEl.innerHTML = `<div class="empty-state" style="padding:36px 18px;">
      <p>No researchers match your current filter selection.</p>
      <button class="btn btn-sm" onclick="resetDirectoryFilters()">Clear Filters</button>
    </div>`;
    return;
  }

  const start = (state.page - 1) * PAGE_SIZE;
  const slice = state.filtered.slice(start, start + PAGE_SIZE);

  listEl.innerHTML = slice.map(r => {
    const selected = r.openalex_id === state.activeId;
    return `
      <div class="researcher-row ${selected ? "selected" : ""}" role="option" aria-selected="${selected}"
           onclick="selectDossier('${escapeHtml(r.openalex_id)}')">
        <div class="row-top">
          <span class="row-name">${escapeHtml(r.name)}</span>
          <span class="country-badge country-${escapeHtml(r.country)}">${escapeHtml(r.country)} &middot; ${escapeHtml(r.affiliation)}</span>
        </div>
        <div class="row-domain">${escapeHtml(r.primary_domain)} &middot; ${escapeHtml(r.field || "")}</div>
        <div class="row-metrics">
          <span>h-index: <strong>${r.h_index}</strong> &middot; Citations: <strong>${fmtNum(r.cited_by_count)}</strong></span>
          <span>${r.publications_count} papers</span>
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

  const dossierEl = document.getElementById("dir-dossier");
  try {
    const r = await fetch(`/api/researchers/${encodeURIComponent(authorId)}`).then(res => res.json());
    if (r.error) return;
    state.activeDossier = r;
    renderDossier(r);
  } catch (err) {
    dossierEl.innerHTML = `<div class="empty-state"><p>Could not load researcher profile.</p></div>`;
  }
}

function renderDossier(r) {
  const inTeam = state.consortium.some(c => c.openalex_id === r.openalex_id);
  const pubs = r.publications || [];
  const abstractsCnt = pubs.filter(p => p.abstract).length;
  const coauthors = (r.coauthors || []).slice(0, 12);
  const countryFull = COUNTRY_NAMES[r.country] || r.country;

  const orcidLink = r.orcid
    ? `<a href="${escapeHtml(r.orcid)}" target="_blank" rel="noopener">ORCID: ${escapeHtml(r.orcid.replace("https://orcid.org/", ""))} &nearr;</a>`
    : `<span>ORCID: Not listed</span>`;

  const openalexLink = `<a href="https://openalex.org/${escapeHtml(r.openalex_id)}" target="_blank" rel="noopener">OpenAlex: ${escapeHtml(r.openalex_id)} &nearr;</a>`;

  const compsHtml = (r.competencies || []).map(c =>
    `<button class="tag tag-clickable" title="Filter directory by this competency" onclick="filterDirectoryBySkill('${escapeHtml(c)}')">${escapeHtml(c)}</button>`
  ).join("");

  const topicsHtml = (r.topics || []).slice(0, 10).map(t =>
    `<span class="tag">${escapeHtml(t)}</span>`
  ).join("");

  const pubsHtml = pubs.map(p => {
    const title = cleanDisplayTitle(p.title);
    const doi = p.doi ? (p.doi.startsWith("http") ? p.doi : `https://doi.org/${p.doi}`) : "";
    return `
      <div class="pub-item">
        <div class="pub-header">
          <div class="pub-title">${escapeHtml(title)}</div>
          <span class="pub-year">${escapeHtml(p.publication_year || "n.d.")}</span>
        </div>
        ${p.abstract ? `<p class="pub-abstract">${escapeHtml(p.abstract)}</p>` : `<p class="pub-abstract" style="font-style:italic;color:var(--ink-muted);">Abstract unavailable in OpenAlex metadata.</p>`}
        <div class="pub-footer">
          <div class="tag-group">
            ${(p.topics || []).slice(0, 3).map(t => `<span class="tag" style="font-size:0.7rem;padding:1px 6px;">${escapeHtml(t)}</span>`).join("")}
          </div>
          ${doi ? `<a class="pub-doi" href="${escapeHtml(doi)}" target="_blank" rel="noopener">DOI &nearr;</a>` : ""}
        </div>
      </div>
    `;
  }).join("");

  document.getElementById("dir-dossier").innerHTML = `
    <div class="dossier-hero">
      <div class="dossier-top">
        <div>
          <h2 class="dossier-name">${escapeHtml(r.name)}</h2>
          <div class="dossier-affil">
            <span class="country-badge country-${escapeHtml(r.country)}">${escapeHtml(r.country)} &middot; ${escapeHtml(countryFull)}</span>
            <strong>${escapeHtml(r.affiliation_full || r.affiliation)}</strong>
            ${r.city ? `<span>&middot; ${escapeHtml(r.city)}</span>` : ""}
          </div>
          <div class="dossier-ids">
            ${openalexLink}
            <span>&middot;</span>
            ${orcidLink}
          </div>
        </div>
      </div>

      <div class="dossier-actions">
        <button class="btn btn-primary" onclick="openMatchmakerFor('${escapeHtml(r.openalex_id)}', 'complementarity')">
          Find Collaborators &rarr;
        </button>
        <button class="btn btn-teal" onclick="autoAssembleConsortium('${escapeHtml(r.openalex_id)}')">
          Auto-Build PL–DE–FR Team
        </button>
        <button class="btn ${inTeam ? "btn-selected" : ""}" onclick="toggleConsortiumById('${escapeHtml(r.openalex_id)}')">
          ${inTeam ? "&#10003; In Consortium" : "+ Add to Consortium"}
        </button>
      </div>
    </div>

    <div class="kpi-strip">
      <div class="kpi-cell">
        <div class="kpi-value">${fmtNum(r.cited_by_count)}</div>
        <div class="kpi-label">Citations</div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-value">${r.h_index || 0}</div>
        <div class="kpi-label">h-index</div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-value">${fmtNum(r.works_count)}</div>
        <div class="kpi-label">Total Works</div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-value">${abstractsCnt} / ${pubs.length}</div>
        <div class="kpi-label">Abstracts Indexed</div>
      </div>
    </div>

    <div class="dossier-body">
      <div>
        <h3 class="section-heading">Research Profile Summary</h3>
        <p class="bio-prose">${escapeHtml(r.profile_summary || "No profile summary available.")}</p>
      </div>

      <div>
        <h3 class="section-heading">Extracted Competencies (Click to Search Similar Scholars)</h3>
        <div class="tag-group">${compsHtml || `<span class="tag">${escapeHtml(r.field || "General Research")}</span>`}</div>
      </div>

      ${topicsHtml ? `
        <div>
          <h3 class="section-heading">OpenAlex Research Topics</h3>
          <div class="tag-group">${topicsHtml}</div>
        </div>
      ` : ""}

      ${coauthors.length ? `
        <div>
          <h3 class="section-heading">Known Co-Authors (${(r.coauthors || []).length})</h3>
          <div class="tag-group">
            ${coauthors.map(ca => `<span class="tag">${escapeHtml(ca)}</span>`).join("")}
            ${(r.coauthors || []).length > 12 ? `<span class="tag">+${r.coauthors.length - 12} more</span>` : ""}
          </div>
        </div>
      ` : ""}

      <div>
        <h3 class="section-heading">Recent OpenAlex Publications &amp; Reconstructed Abstracts (${pubs.length})</h3>
        <div class="pub-list">${pubsHtml || `<p style="font-size:0.84rem;color:var(--ink-muted);">No publications stored.</p>`}</div>
      </div>
    </div>
  `;
}

/* ==========================================================================
   View 2: Partner Matchmaker + RAG Explanations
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
    el.innerHTML = `<h2>Select a Researcher to Match</h2><div class="anchor-sub">Search on the right to choose an anchor scholar.</div>`;
    return;
  }
  el.innerHTML = `
    <div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:var(--ink-muted);margin-bottom:3px;">
      Matching Partners For
    </div>
    <h2>${escapeHtml(r.name)}</h2>
    <div class="anchor-sub">
      <span class="country-badge country-${escapeHtml(r.country)}">${escapeHtml(r.country)} &middot; ${escapeHtml(r.affiliation)}</span>
      <span><strong>${escapeHtml(r.primary_domain)}</strong> (${escapeHtml(r.field || "")})</span>
      <span class="mono">&middot; h-index ${r.h_index || 0}</span>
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
  const btnSim = document.getElementById("mode-btn-similarity");
  const btnComp = document.getElementById("mode-btn-complementarity");
  const btnCmp = document.getElementById("mode-btn-compare");

  btnSim.className = "mode-card" + (state.matchMode === "similarity" ? " active" : "");
  btnComp.className = "mode-card" + (state.matchMode === "complementarity" ? " active-teal" : "");
  btnCmp.className = "mode-card" + (state.matchMode === "compare" ? " active" : "");
}

async function loadMatchmaker() {
  const container = document.getElementById("match-results-container");
  if (!state.matchSource) {
    container.innerHTML = `<div class="surface empty-state"><h3>No Anchor Researcher Selected</h3><p>Use the switcher above to select a researcher.</p></div>`;
    return;
  }

  container.innerHTML = `<div class="surface empty-state"><p>Computing 128-D semantic vectors and synergy scores...</p></div>`;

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
      const simCards = (data.similarity || []).map((item, idx) => renderMatchCard(item, idx + 1, "similarity")).join("");
      const compCards = (data.complementarity || []).map((item, idx) => renderMatchCard(item, idx + 1, "complementarity")).join("");

      container.innerHTML = `
        <div class="compare-grid">
          <div>
            <div class="compare-column-head">
              <h3 style="color:var(--accent-primary);">Topic Similarity (Domain Peers)</h3>
              <span class="mono" style="font-size:0.74rem;color:var(--ink-muted);">Top ${(data.similarity || []).length}</span>
            </div>
            <div class="match-stack">${simCards || `<div class="surface empty-state"><p>No peer matches found for current filters.</p></div>`}</div>
          </div>
          <div>
            <div class="compare-column-head">
              <h3 style="color:var(--accent-teal);">Skill Complementarity (Interdisciplinary)</h3>
              <span class="mono" style="font-size:0.74rem;color:var(--ink-muted);">Top ${(data.complementarity || []).length}</span>
            </div>
            <div class="match-stack">${compCards || `<div class="surface empty-state"><p>No complementary matches found for current filters.</p></div>`}</div>
          </div>
        </div>
      `;
    } else {
      const list = data.results || [];
      if (!list.length) {
        container.innerHTML = `<div class="surface empty-state"><h3>No Partners Match Current Constraints</h3><p>Try clearing the target country or domain filter above.</p></div>`;
        return;
      }
      container.innerHTML = `<div class="match-stack">${list.map((item, idx) => renderMatchCard(item, idx + 1, state.matchMode)).join("")}</div>`;
    }
  } catch (err) {
    container.innerHTML = `<div class="surface empty-state"><p>Error computing recommendations.</p></div>`;
  }
}

function renderMatchCard(item, rank, cardMode) {
  const p = item.researcher;
  const pct = (item.score * 100).toFixed(1);
  const bd = item.score_breakdown || {};
  const inTeam = state.consortium.some(c => c.openalex_id === p.openalex_id);
  const ragKey = `${state.matchSource.openalex_id}_${p.openalex_id}_${cardMode}`;
  const isRagOpen = Boolean(state.ragOpen[ragKey]);

  let breakdownHtml = "";
  if (cardMode === "similarity") {
    const cos = Math.round((bd.semantic_cosine || item.similarity_score || 0) * 100);
    const jac = Math.round(((bd.topic_jaccard || 0) * 0.6 + (bd.competency_jaccard || 0) * 0.4) * 100);
    const fld = Math.round((bd.discipline_alignment || 0) * 100);
    breakdownHtml = `
      <div class="breakdown-grid">
        <div>
          <div class="metric-mini-label"><span>Vector Cosine</span><strong>${(bd.semantic_cosine || item.similarity_score || 0).toFixed(2)}</strong></div>
          <div class="bar-track"><div class="bar-fill" style="width:${cos}%;"></div></div>
        </div>
        <div>
          <div class="metric-mini-label"><span>Topic Overlap</span><strong>${jac}%</strong></div>
          <div class="bar-track"><div class="bar-fill emerald" style="width:${jac}%;"></div></div>
        </div>
        <div>
          <div class="metric-mini-label"><span>Discipline Match</span><strong>${fld}%</strong></div>
          <div class="bar-track"><div class="bar-fill amber" style="width:${fld}%;"></div></div>
        </div>
      </div>
    `;
  } else {
    const syn = Math.round((bd.domain_synergy || item.synergy_weight || 0) * 100);
    const brg = Math.round((bd.methodological_bridge || 0) * 100);
    const nov = Math.round((bd.novel_skill_ratio || 0) * 100);
    breakdownHtml = `
      <div class="breakdown-grid">
        <div>
          <div class="metric-mini-label"><span>Domain Synergy</span><strong>${syn}%</strong></div>
          <div class="bar-track"><div class="bar-fill teal" style="width:${syn}%;"></div></div>
        </div>
        <div>
          <div class="metric-mini-label"><span>Method Bridge</span><strong>${brg}%</strong></div>
          <div class="bar-track"><div class="bar-fill" style="width:${brg}%;"></div></div>
        </div>
        <div>
          <div class="metric-mini-label"><span>Novel Skills</span><strong>${nov}%</strong></div>
          <div class="bar-track"><div class="bar-fill emerald" style="width:${nov}%;"></div></div>
        </div>
      </div>
    `;
  }

  const tags = cardMode === "similarity"
    ? (item.shared_competencies && item.shared_competencies.length ? item.shared_competencies : item.shared_topics || [])
    : (item.partner_unique_skills || []);
  const tagClass = cardMode === "similarity" ? "tag tag-match" : "tag tag-novel";
  const tagHeading = cardMode === "similarity" ? "Shared Areas:" : "Unique Skills Added:";
  const cosineDisp = (bd.semantic_cosine !== undefined ? bd.semantic_cosine : (item.similarity_score ?? item.similarity_baseline ?? 0)).toFixed(3);

  return `
    <article class="match-card" id="match-card-${escapeHtml(ragKey)}">
      <div class="match-head">
        <div class="match-identity">
          <div class="rank-num">${rank}</div>
          <div>
            <div class="match-name" onclick="jumpToDossier('${escapeHtml(p.openalex_id)}')">${escapeHtml(p.name)}</div>
            <div class="match-meta">
              <span class="country-badge country-${escapeHtml(p.country)}">${escapeHtml(p.country)} &middot; ${escapeHtml(p.affiliation)}</span>
              <span><strong>${escapeHtml(p.primary_domain)}</strong> (${escapeHtml(p.field || "")})</span>
              <span class="mono">&middot; h-index ${p.h_index || 0}</span>
            </div>
          </div>
        </div>
        <div class="score-pill">
          <span class="score-pct">${pct}% Match</span>
          <div class="score-sub">Cosine: ${cosineDisp}</div>
        </div>
      </div>

      ${breakdownHtml}

      <p class="match-rationale">${escapeHtml(item.rationale || "")}</p>

      <div class="match-footer">
        <div class="tag-group" style="align-items:center;">
          ${tags.length ? `<span style="font-size:0.73rem;font-weight:600;color:var(--ink-muted);margin-right:3px;">${tagHeading}</span>` : ""}
          ${tags.slice(0, 4).map(t => `<span class="${tagClass}">${escapeHtml(t)}</span>`).join("")}
        </div>
        <div class="match-actions">
          <button class="btn btn-sm ${isRagOpen ? "btn-teal" : ""}" onclick="toggleRagExplanation('${escapeHtml(p.openalex_id)}', '${cardMode}')">
            ${isRagOpen ? "Hide RAG Evidence" : "Explain with RAG"}
          </button>
          <button class="btn btn-sm ${inTeam ? "btn-selected" : ""}" onclick="toggleConsortiumById('${escapeHtml(p.openalex_id)}')">
            ${inTeam ? "&#10003; In Team" : "+ Consortium"}
          </button>
          <button class="btn btn-sm btn-subtle" onclick="pairInProposal('${escapeHtml(p.openalex_id)}')" title="Open Proposal Builder with this pair">
            Draft Proposal &rarr;
          </button>
        </div>
      </div>

      <div id="rag-slot-${escapeHtml(ragKey)}">${isRagOpen && state.ragCache[ragKey] ? renderRagPanel(state.ragCache[ragKey]) : ""}</div>
    </article>
  `;
}

async function toggleRagExplanation(targetId, cardMode) {
  if (!state.matchSource) return;
  const ragKey = `${state.matchSource.openalex_id}_${targetId}_${cardMode}`;
  const slot = document.getElementById(`rag-slot-${ragKey}`);
  const card = document.getElementById(`match-card-${ragKey}`);

  if (state.ragOpen[ragKey]) {
    state.ragOpen[ragKey] = false;
    if (slot) slot.innerHTML = "";
    const btn = card && card.querySelector(".match-actions button");
    if (btn) { btn.textContent = "Explain with RAG"; btn.classList.remove("btn-teal"); }
    return;
  }

  state.ragOpen[ragKey] = true;
  if (slot) slot.innerHTML = `<div class="rag-panel"><span style="font-size:0.82rem;color:var(--ink-muted);">Retrieving matching publications &amp; abstract evidence...</span></div>`;

  if (!state.ragCache[ragKey]) {
    const res = await fetch("/api/explain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_id: state.matchSource.openalex_id,
        target_id: targetId,
        mode: cardMode,
      }),
    }).then(r => r.json());
    state.ragCache[ragKey] = res;
  }

  if (slot) slot.innerHTML = renderRagPanel(state.ragCache[ragKey]);
  const btn = card && card.querySelector(".match-actions button");
  if (btn) { btn.textContent = "Hide RAG Evidence"; btn.classList.add("btn-teal"); }
}

function renderRagPanel(exp) {
  if (!exp || exp.error) {
    return `<div class="rag-panel">Unable to generate explanation.</div>`;
  }
  const pa = exp.researcher_a.cited_publication || {};
  const pb = exp.researcher_b.cited_publication || {};
  const doiA = pa.doi ? (pa.doi.startsWith("http") ? pa.doi : `https://doi.org/${pa.doi}`) : "";
  const doiB = pb.doi ? (pb.doi.startsWith("http") ? pb.doi : `https://doi.org/${pb.doi}`) : "";

  return `
    <div class="rag-panel">
      <div class="rag-header">
        <span class="rag-title">${escapeHtml(exp.mode)}</span>
        <span class="rag-engine">${escapeHtml(exp.engine || "RAG Evidence")}</span>
      </div>

      <p class="rag-prose">${escapeHtml(exp.detailed_explanation)}</p>

      <div class="rag-evidence-grid">
        <div class="rag-citation">
          <div class="rag-cite-author">Cited Work &middot; ${escapeHtml(exp.researcher_a.name)} (${escapeHtml(pa.year)})</div>
          <div class="rag-cite-title">${escapeHtml(cleanDisplayTitle(pa.title))}</div>
          ${pa.abstract_excerpt ? `<div class="rag-cite-excerpt">"${escapeHtml(pa.abstract_excerpt)}"</div>` : ""}
          ${doiA ? `<div style="margin-top:6px;"><a class="pub-doi" style="font-size:0.72rem;" href="${escapeHtml(doiA)}" target="_blank" rel="noopener">View DOI &nearr;</a></div>` : ""}
        </div>

        <div class="rag-citation">
          <div class="rag-cite-author">Cited Work &middot; ${escapeHtml(exp.researcher_b.name)} (${escapeHtml(pb.year)})</div>
          <div class="rag-cite-title">${escapeHtml(cleanDisplayTitle(pb.title))}</div>
          ${pb.abstract_excerpt ? `<div class="rag-cite-excerpt">"${escapeHtml(pb.abstract_excerpt)}"</div>` : ""}
          ${doiB ? `<div style="margin-top:6px;"><a class="pub-doi" style="font-size:0.72rem;" href="${escapeHtml(doiB)}" target="_blank" rel="noopener">View DOI &nearr;</a></div>` : ""}
        </div>
      </div>

      ${(exp.shared_keywords && exp.shared_keywords.length) ? `
        <div class="tag-group" style="align-items:center;">
          <span style="font-size:0.72rem;font-weight:700;color:var(--ink-muted);text-transform:uppercase;margin-right:4px;">Bridge Concepts:</span>
          ${exp.shared_keywords.map(k => `<span class="tag tag-match">${escapeHtml(k)}</span>`).join("")}
        </div>
      ` : ""}
    </div>
  `;
}

/* ==========================================================================
   View 3: Consortium & Proposal Builder
   ========================================================================== */

function toggleConsortiumById(authorId) {
  const existingIdx = state.consortium.findIndex(c => c.openalex_id === authorId);
  if (existingIdx >= 0) {
    const removed = state.consortium[existingIdx];
    state.consortium.splice(existingIdx, 1);
    showToast(`Removed ${removed.name} from consortium`);
  } else {
    const scholar = state.catalogAll.find(r => r.openalex_id === authorId) ||
                    (state.activeDossier && state.activeDossier.openalex_id === authorId ? state.activeDossier : null);
    if (!scholar) return;
    if (state.consortium.length >= 3) {
      showToast("Consortium is full (maximum 3 scholars). Remove one first.");
      return;
    }
    state.consortium.push(scholar);
    showToast(`Added ${scholar.name} to consortium (${state.consortium.length}/3)`);
  }
  syncConsortiumUI();
}

function addToConsortium(scholar) {
  if (state.consortium.some(c => c.openalex_id === scholar.openalex_id)) {
    showToast(`${scholar.name} is already in the consortium`);
    return;
  }
  if (state.consortium.length >= 3) {
    showToast("Consortium supports up to 3 researchers.");
    return;
  }
  state.consortium.push(scholar);
  showToast(`Added ${scholar.name} to consortium`);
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
    <div class="empty-state">
      <h3>Ready to Synthesize a Joint Grant Proposal</h3>
      <p>Select 2 or 3 researchers on the left — or click <strong>Auto-Assemble PL–DE–FR</strong> — to automatically generate a structured European grant brief.</p>
      <button class="btn btn-primary" onclick="autoAssembleAndGenerate()">Auto-Assemble PL–DE–FR &amp; Generate Now</button>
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
    showToast("Assembled high-synergy PL–DE–FR Weimar Triangle consortium!");
  }
}

async function autoAssembleAndGenerate() {
  const anchorId = state.activeId || null;
  await autoAssembleConsortium(anchorId);
  await generateProposal();
}

function setFocusTopic(topic) {
  document.getElementById("prop-focus-input").value = topic;
}

function syncConsortiumUI() {
  renderConsortiumSidebar();
  updateConsortiumDock();
  if (state.activeDossier && state.view === "directory") {
    renderDossier(state.activeDossier);
  }
  if (state.view === "matchmaker" && state.matchSource) {
    loadMatchmaker();
  }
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
        <strong>${escapeHtml(c.country)}</strong> ${escapeHtml(c.name)}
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
  const countries = new Set(state.consortium.map(c => c.country));
  const isComplete = countries.has("PL") && countries.has("DE") && countries.has("FR");

  const statusBox = document.getElementById("triangle-status");
  statusBox.className = "triangle-status" + (isComplete ? " complete" : "");
  statusBox.querySelector("span").textContent = isComplete
    ? "Complete Weimar Triangle (PL–DE–FR)"
    : `Weimar Coverage (${countries.size}/3 Countries)`;

  ["PL", "DE", "FR"].forEach(code => {
    const dot = document.getElementById(`dot-${code}`);
    dot.className = "country-dot" + (countries.has(code) ? ` active-${code}` : "");
  });

  let html = "";
  for (let i = 0; i < 3; i++) {
    const c = state.consortium[i];
    if (c) {
      html += `
        <div class="slot-filled">
          <div>
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <strong style="font-size:0.86rem;">${escapeHtml(c.name)}</strong>
              <span class="country-badge country-${escapeHtml(c.country)}">${escapeHtml(c.country)} &middot; ${escapeHtml(c.affiliation)}</span>
            </div>
            <div style="font-size:0.75rem;color:var(--ink-muted);margin-top:3px;">${escapeHtml(c.primary_domain)} &middot; ${escapeHtml(c.field || "")}</div>
          </div>
          <button class="remove-btn" title="Remove partner" onclick="removeFromConsortium('${escapeHtml(c.openalex_id)}')">&times;</button>
        </div>
      `;
    } else {
      html += `<div class="slot-empty">Partner Slot ${i + 1}${i === 2 ? " (Optional for trilateral team)" : " (Required)"}</div>`;
    }
  }
  slotsEl.innerHTML = html;

  const genBtn = document.getElementById("btn-generate-proposal");
  genBtn.disabled = state.consortium.length < 2;
}

async function generateProposal() {
  if (state.consortium.length < 2) {
    showToast("Please select at least 2 researchers first.");
    return;
  }

  const preview = document.getElementById("proposal-preview");
  preview.innerHTML = `<div class="empty-state"><p>Synthesizing grant proposal structure, work packages, and milestones...</p></div>`;

  const focusTopic = document.getElementById("prop-focus-input").value.trim();

  try {
    const prop = await fetch("/api/proposals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        researcher_ids: state.consortium.map(c => c.openalex_id),
        focus_topic: focusTopic,
      }),
    }).then(r => r.json());

    if (prop.error) {
      preview.innerHTML = `<div class="empty-state"><p>${escapeHtml(prop.error)}</p></div>`;
      return;
    }

    state.proposal = prop;
    renderProposalDocument(prop);
    showToast(`Generated proposal ${prop.acronym}`);
  } catch (err) {
    preview.innerHTML = `<div class="empty-state"><p>Failed to generate proposal.</p></div>`;
  }
}

function renderProposalDocument(p) {
  const rosterRows = (p.consortium || []).map((m, idx) => `
    <tr>
      <td class="mono">P${idx + 1}</td>
      <td><strong>${escapeHtml(m.name)}</strong></td>
      <td><span class="country-badge country-${escapeHtml(m.country)}">${escapeHtml(m.country)}</span> ${escapeHtml(m.affiliation_full || m.affiliation)}</td>
      <td>${escapeHtml(m.field || m.domain)}</td>
      <td class="mono">${m.h_index || 0}</td>
    </tr>
  `).join("");

  const wpsHtml = (p.work_packages || []).map(wp => `
    <div class="wp-card">
      <div class="wp-top">
        <span class="wp-id">${escapeHtml(wp.wp_id)}</span>
        <span class="wp-duration">${escapeHtml(wp.duration || "M1–M36")}</span>
      </div>
      <div class="wp-title">${escapeHtml(wp.title)}</div>
      <div class="wp-leader">Lead: ${escapeHtml(wp.leader)}</div>
      <ul class="wp-tasks">
        ${(wp.tasks || []).map(t => `<li>${escapeHtml(t)}</li>`).join("")}
      </ul>
      ${wp.deliverable ? `<div class="wp-deliverable">${escapeHtml(wp.deliverable)}</div>` : ""}
    </div>
  `).join("");

  const roadmapHtml = (p.timeline_milestones || []).map(ms => `
    <div class="roadmap-step">
      <div class="roadmap-phase">${escapeHtml(ms.phase)}</div>
      <div class="roadmap-title">${escapeHtml(ms.title)}</div>
      <p class="roadmap-details">${escapeHtml(ms.details)}</p>
    </div>
  `).join("");

  const eo = p.expected_outcomes || {};

  document.getElementById("proposal-preview").innerHTML = `
    <div class="proposal-doc-header">
      <div style="flex:1;min-width:260px;">
        <div class="proposal-acronym">${escapeHtml(p.acronym)} &middot; ${p.is_weimar_triangle ? "Trilateral Weimar Triangle Grant Concept" : "Cross-Border Grant Concept"}</div>
        <h2 class="proposal-title">${escapeHtml(p.project_title)}</h2>
      </div>
      <div class="no-print" style="display:flex;gap:7px;flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" onclick="downloadProposalMarkdown()">Export .md</button>
        <button class="btn btn-sm" onclick="downloadProposalJson()">Export JSON</button>
        <button class="btn btn-sm" onclick="copyProposalSummary()">Copy Summary</button>
        <button class="btn btn-sm btn-subtle" onclick="window.print()">Print / PDF</button>
      </div>
    </div>

    <div class="proposal-meta-strip">
      <div class="proposal-meta-item">
        <label>Duration</label>
        <span class="mono">${p.duration_months || 36} Months</span>
      </div>
      <div class="proposal-meta-item">
        <label>Indicative Budget</label>
        <span class="mono">${escapeHtml(p.estimated_budget_eur || "€1.2M – €1.8M")}</span>
      </div>
      <div class="proposal-meta-item">
        <label>Countries Covered</label>
        <span class="mono">${(p.countries_covered || []).join(" · ")}</span>
      </div>
      <div class="proposal-meta-item">
        <label>Synthesis Engine</label>
        <span>${escapeHtml(p.generation_engine || "Semantic Synthesis")}</span>
      </div>
    </div>

    <div class="proposal-section">
      <h3>1. Executive Scientific Rationale</h3>
      <p class="bio-prose">${escapeHtml(p.scientific_rationale)}</p>
    </div>

    <div class="proposal-section">
      <h3>2. Consortium Partners &amp; Institutional Roles</h3>
      <div class="data-table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Role</th>
              <th>Principal Investigator</th>
              <th>Institution</th>
              <th>Primary Discipline</th>
              <th>h-index</th>
            </tr>
          </thead>
          <tbody>${rosterRows}</tbody>
        </table>
      </div>
    </div>

    <div class="proposal-section">
      <h3>3. Work Packages &amp; Competency Division (WP1–WP${(p.work_packages || []).length})</h3>
      <div class="wp-grid">${wpsHtml}</div>
    </div>

    <div class="proposal-section">
      <h3>4. 36-Month Implementation Roadmap</h3>
      <div class="roadmap-grid">${roadmapHtml}</div>
    </div>

    <div class="proposal-section">
      <h3>5. Expected Outcomes &amp; Funding Alignment</h3>
      <div class="outcomes-grid">
        <div class="outcome-box">
          <h4>Peer-Reviewed Publications</h4>
          <ul>${(eo.publications || []).map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
        </div>
        <div class="outcome-box">
          <h4>Open Science &amp; Technical Artifacts</h4>
          <ul>${(eo.software_and_artifacts || []).map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
        </div>
        <div class="outcome-box">
          <h4>Target European Funding Calls</h4>
          <ul>${(eo.grant_applications || []).map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
        </div>
        <div class="outcome-box">
          <h4>Long-Term International Impact</h4>
          <p style="margin:0;font-size:0.8rem;color:var(--ink-secondary);line-height:1.55;">${escapeHtml(eo.international_impact || "")}</p>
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
    "## 2. Consortium Partners",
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
  lines.push("### Publications");
  (eo.publications || []).forEach(x => lines.push(`- ${x}`));
  lines.push("### Open Science Artifacts");
  (eo.software_and_artifacts || []).forEach(x => lines.push(`- ${x}`));
  lines.push("### Target Funding Schemes");
  (eo.grant_applications || []).forEach(x => lines.push(`- ${x}`));
  lines.push("");
  lines.push(`**International Impact:** ${eo.international_impact || ""}`);
  return lines.join("\n");
}

function downloadProposalMarkdown() {
  if (!state.proposal) return;
  const md = buildProposalMarkdown(state.proposal);
  triggerDownload(`${state.proposal.acronym.toLowerCase()}_proposal.md`, md, "text/markdown");
  showToast("Downloaded Markdown proposal (.md)");
}

function downloadProposalJson() {
  if (!state.proposal) return;
  triggerDownload(`${state.proposal.acronym.toLowerCase()}_proposal.json`, JSON.stringify(state.proposal, null, 2), "application/json");
  showToast("Downloaded structured JSON proposal");
}

function copyProposalSummary() {
  if (!state.proposal) return;
  const md = buildProposalMarkdown(state.proposal);
  navigator.clipboard.writeText(md).then(() => showToast("Proposal copied to clipboard"));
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
   View 4: Analytics & Benchmark Evaluation
   ========================================================================== */

function renderAnalytics() {
  const s = state.stats;
  const b = state.benchmarks;
  if (!s || !b) return;

  const absPct = Math.round((s.total_abstracts / Math.max(1, s.total_publications)) * 100);

  document.getElementById("analytics-kpis").innerHTML = `
    <div class="surface stat-kpi-card">
      <div class="stat-kpi-val">${fmtNum(s.total_researchers)}</div>
      <div class="stat-kpi-label">Indexed Researchers</div>
      <div class="stat-kpi-note">PL ${s.countries.PL || 0} &middot; DE ${s.countries.DE || 0} &middot; FR ${s.countries.FR || 0}</div>
    </div>
    <div class="surface stat-kpi-card">
      <div class="stat-kpi-val">${fmtNum(s.total_publications)}</div>
      <div class="stat-kpi-label">OpenAlex Publications</div>
      <div class="stat-kpi-note">${fmtNum(s.total_abstracts)} abstracts (${absPct}%)</div>
    </div>
    <div class="surface stat-kpi-card">
      <div class="stat-kpi-val">${b.summary.overall.p5}%</div>
      <div class="stat-kpi-label">System Precision@5</div>
      <div class="stat-kpi-note">vs. ${b.summary.random_baseline.p5}% random baseline</div>
    </div>
    <div class="surface stat-kpi-card">
      <div class="stat-kpi-val">${b.summary.proposal_avg_score} <span style="font-size:1rem;color:var(--ink-muted);">/ 5.0</span></div>
      <div class="stat-kpi-label">Proposal Quality Score</div>
      <div class="stat-kpi-note">ORCID verified: ${s.orcid_pct}%</div>
    </div>
  `;

  // Institutions chart
  const maxInst = Math.max(...s.institutions.map(i => i.count), 1);
  document.getElementById("chart-institutions").innerHTML = s.institutions.map(i => `
    <div class="hbar-row" onclick="filterDirectoryByInstitution('${escapeHtml(i.short_name)}')" title="Filter directory by ${escapeHtml(i.full_name)}">
      <div class="hbar-label">
        <span class="country-badge country-${escapeHtml(i.country)}" style="padding:1px 5px;font-size:0.66rem;margin-right:5px;">${escapeHtml(i.country)}</span>
        ${escapeHtml(i.short_name)}
      </div>
      <div class="hbar-track"><div class="hbar-fill ${escapeHtml(i.country)}" style="width:${(i.count / maxInst) * 100}%;"></div></div>
      <div class="hbar-num">${i.count}</div>
    </div>
  `).join("");

  // Domains chart
  const maxDom = Math.max(...s.domains.map(d => d.count), 1);
  document.getElementById("chart-domains").innerHTML = s.domains.map(d => `
    <div class="hbar-row" onclick="filterDirectoryByDomain('${escapeHtml(d.name)}')" title="Filter directory by ${escapeHtml(d.name)}">
      <div class="hbar-label">${escapeHtml(d.name)}</div>
      <div class="hbar-track"><div class="hbar-fill" style="width:${(d.count / maxDom) * 100}%;"></div></div>
      <div class="hbar-num">${d.count}</div>
    </div>
  `).join("");

  // Benchmark summary cards
  const sum = b.summary;
  document.getElementById("benchmark-summary").innerHTML = `
    <div class="bench-card">
      <div class="bench-card-title">Topic Similarity (12 Scenarios)</div>
      <div class="bench-big" style="color:var(--accent-primary);">${sum.similarity.p5}%</div>
      <div class="bench-sub">P@5 &middot; P@10: ${sum.similarity.p10}% &middot; MAP: ${sum.similarity.map10}%</div>
    </div>
    <div class="bench-card">
      <div class="bench-card-title">Skill Complementarity (12)</div>
      <div class="bench-big" style="color:var(--accent-teal);">${sum.complementarity.p5}%</div>
      <div class="bench-sub">P@5 &middot; P@10: ${sum.complementarity.p10}% &middot; MAP: ${sum.complementarity.map10}%</div>
    </div>
    <div class="bench-card">
      <div class="bench-card-title">Combined System Mean (24)</div>
      <div class="bench-big" style="color:var(--accent-emerald);">${sum.overall.p5}%</div>
      <div class="bench-sub">P@5 &middot; P@10: ${sum.overall.p10}% &middot; MAP: ${sum.overall.map10}%</div>
    </div>
    <div class="bench-card">
      <div class="bench-card-title">Random Baseline Comparison</div>
      <div class="bench-big" style="color:var(--ink-muted);">${sum.random_baseline.p5}%</div>
      <div class="bench-sub">+${(sum.overall.p5 - sum.random_baseline.p5).toFixed(1)} pp lift over random</div>
    </div>
  `;

  renderBenchmarkTable();

  // Proposals evaluation table
  document.getElementById("proposals-eval-tbody").innerHTML = (b.evaluated_proposals || []).map(ep => `
    <tr>
      <td class="mono">${ep.id}</td>
      <td class="mono" style="font-weight:650;">${escapeHtml(ep.acronym)}</td>
      <td class="mono">${ep.coherence.toFixed(1)}</td>
      <td class="mono">${ep.roles.toFixed(1)}</td>
      <td class="mono">${ep.innovation.toFixed(1)}</td>
      <td class="mono">${ep.feasibility.toFixed(1)}</td>
      <td class="mono" style="font-weight:700;color:var(--accent-emerald);">${ep.overall.toFixed(2)} / 5.0</td>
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
        <strong>${escapeHtml(sc.goal)}</strong>
        <div style="font-size:0.74rem;color:var(--ink-muted);">${escapeHtml(sc.field)}</div>
      </td>
      <td><span class="mode-pill ${escapeHtml(sc.type)}">${escapeHtml(sc.type)}</span></td>
      <td>
        <strong>${escapeHtml(sc.source_name)}</strong>
        <div style="font-size:0.74rem;color:var(--ink-muted);">${escapeHtml(sc.source_affil)}</div>
      </td>
      <td class="mono" style="font-weight:650;">${sc.p5.toFixed(0)}%</td>
      <td class="mono">${sc.p10.toFixed(0)}%</td>
      <td class="mono">${sc.map10.toFixed(1)}%</td>
      <td class="mono" style="color:var(--ink-muted);">${sc.p5_random.toFixed(0)}%</td>
      <td>
        ${sc.source_id
          ? `<button class="btn btn-xs" onclick="openMatchmakerFor('${escapeHtml(sc.source_id)}', '${escapeHtml(sc.type)}')">Test Live &rarr;</button>`
          : `<span style="color:var(--ink-muted);font-size:0.74rem;">—</span>`}
      </td>
    </tr>
  `).join("");
}

// Launch app
initApp();
