const CATEGORY_ICONS = {
  "Clothing and textile shops": "👕",
  "Gold and jewellery shops": "💍",
  "Retail shops": "🏬",
  "Wholesale businesses": "📦",
  "Supermarkets and grocery stores": "🛒",
  "Mobile and electronics shops": "📱",
  "Furniture shops": "🪑",
  "Restaurants and hotels": "🍽️",
  "Bakeries and sweet shops": "🍰",
  "Hospitals and clinics": "🏥",
  "Medical and pharmacy shops": "💊",
  "Beauty parlours and salons": "💇",
  "Automobile showrooms": "🚗",
  "Real estate companies": "🏘️",
  "Construction companies": "🏗️",
  "Hardware shops": "🔧",
  "Electrical shops": "💡",
  "Interior designers": "🛋️",
  "Educational institutions": "🎓",
  "Software and IT companies": "💻",
  "Manufacturing companies": "🏭",
  "Agricultural businesses": "🌾",
  "Travel agencies": "✈️",
  "Local service providers": "🛠️",
  "Other small and large businesses": "🏢",
};

const NA = "Not Available";
const KPI_IDS = [
  "kpiTotal",
  "kpiClothing",
  "kpiJewellery",
  "kpiRetail",
  "kpiCompanies",
  "kpiWithWebsite",
  "kpiWithoutWebsite",
];

const state = {
  page: 1,
  perPage: 25,
  totalPages: 1,
  filters: {
    q: "",
    category: "all",
    town: "all",
    mandal: "all",
    phone_available: "all",
    website_available: "all",
  },
  pollTimer: null,
  lastTotalCount: -1,
};

function iconFor(cat) {
  return CATEGORY_ICONS[cat] || "🏢";
}

function esc(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    el.hidden = true;
  }, 3000);
}

function showApiError(message) {
  const banner = document.getElementById("apiErrorBanner");
  document.getElementById("apiErrorText").textContent = message;
  banner.hidden = false;
}

function clearApiError() {
  document.getElementById("apiErrorBanner").hidden = true;
}

function setKpiPlaceholder(text) {
  KPI_IDS.forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  });
}

async function apiFetchJson(url, options = {}) {
  const res = await fetch(url, options);
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const msg = (data && (data.error || data.message)) || `Request failed (HTTP ${res.status})`;
    throw new Error(msg);
  }
  return data;
}

function switchTab(tabName) {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
  document.getElementById("navLinks").classList.remove("open");
  document.getElementById("navToggle").setAttribute("aria-expanded", "false");
}

function buildFilterQuery(includePaging = true) {
  const params = new URLSearchParams();
  if (state.filters.q) params.set("q", state.filters.q);
  if (state.filters.category !== "all") params.set("category", state.filters.category);
  if (state.filters.town !== "all") params.set("town", state.filters.town);
  if (state.filters.mandal !== "all") params.set("mandal", state.filters.mandal);
  if (state.filters.phone_available !== "all") params.set("phone_available", state.filters.phone_available);
  if (state.filters.website_available !== "all") params.set("website_available", state.filters.website_available);
  if (includePaging) {
    params.set("page", String(state.page));
    params.set("per_page", String(state.perPage));
  }
  return params.toString();
}

async function loadDashboard() {
  const catList = document.getElementById("categoryCountsList");
  const locList = document.getElementById("locationCountsList");
  setKpiPlaceholder("...");
  catList.innerHTML = `<p class="muted small">Loading category counts...</p>`;
  locList.innerHTML = `<p class="muted small">Loading location counts...</p>`;

  try {
    const data = await apiFetchJson("/api/dashboard");
    clearApiError();

    document.getElementById("kpiTotal").textContent = data.total_businesses.toLocaleString();
    document.getElementById("kpiClothing").textContent = data.total_clothing_shops.toLocaleString();
    document.getElementById("kpiJewellery").textContent = data.total_jewellery_shops.toLocaleString();
    document.getElementById("kpiRetail").textContent = data.total_retail_shops.toLocaleString();
    document.getElementById("kpiCompanies").textContent = data.total_companies.toLocaleString();
    document.getElementById("kpiWithWebsite").textContent = data.businesses_with_websites.toLocaleString();
    document.getElementById("kpiWithoutWebsite").textContent = data.businesses_without_confirmed_websites.toLocaleString();

    catList.innerHTML = data.category_counts
      .map(
        (item) => `
        <button class="count-item" data-filter-cat="${esc(item.category)}">
          <span class="count-item-label"><span>${iconFor(item.category)}</span><span>${esc(item.category)}</span></span>
          <span class="count-badge">${item.count}</span>
        </button>`
      )
      .join("");

    catList.querySelectorAll("[data-filter-cat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.filters.category = btn.dataset.filterCat;
        document.getElementById("filterCategory").value = state.filters.category;
        state.page = 1;
        switchTab("directory");
        loadBusinesses();
      });
    });

    if (!data.location_counts.length) {
      locList.innerHTML = `<p class="muted small">No businesses found in the cloud database yet.</p>`;
    } else {
      locList.innerHTML = data.location_counts
        .map(
          (item) => `
          <button class="count-item" data-filter-loc="${esc(item.location)}">
            <span class="count-item-label">📍 <span>${esc(item.location)}</span></span>
            <span class="count-badge">${item.count}</span>
          </button>`
        )
        .join("");

      locList.querySelectorAll("[data-filter-loc]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const loc = btn.dataset.filterLoc;
          const townSel = document.getElementById("filterTown");
          if ([...townSel.options].some((o) => o.value === loc)) {
            state.filters.town = loc;
            townSel.value = loc;
          } else {
            state.filters.q = loc;
            document.getElementById("searchInput").value = loc;
          }
          state.page = 1;
          switchTab("directory");
          loadBusinesses();
        });
      });
    }
  } catch (err) {
    // Never display zero counts when an API request fails
    setKpiPlaceholder("—");
    catList.innerHTML = `<p class="muted small">Failed to load category counts: ${esc(err.message)}</p>`;
    locList.innerHTML = `<p class="muted small">Failed to load location counts: ${esc(err.message)}</p>`;
    showApiError(err.message);
  }
}

async function loadFilterOptions() {
  try {
    const data = await apiFetchJson("/api/filters");

    const catSelect = document.getElementById("filterCategory");
    const gCatSelect = document.getElementById("googleCategorySelect");
    catSelect.innerHTML = `<option value="all">All Categories</option>`;
    gCatSelect.innerHTML = `<option value="all">Top 10 Commercial Categories</option>`;

    data.categories.forEach((c) => {
      catSelect.add(new Option(`${iconFor(c)} ${c}`, c));
      gCatSelect.add(new Option(c, c));
    });

    const townSelect = document.getElementById("filterTown");
    const osmTownSelect = document.getElementById("osmTownSelect");
    const googleTownSelect = document.getElementById("googleTownSelect");
    townSelect.innerHTML = `<option value="all">All Towns</option>`;
    osmTownSelect.innerHTML = `<option value="">-- Use Scope Above --</option>`;
    googleTownSelect.innerHTML = "";

    data.towns.forEach((t) => {
      townSelect.add(new Option(t, t));
      osmTownSelect.add(new Option(t, t));
      googleTownSelect.add(new Option(t, t));
    });
    if ([...googleTownSelect.options].some((o) => o.value === "Ongole")) {
      googleTownSelect.value = "Ongole";
    }

    const mandalSelect = document.getElementById("filterMandal");
    mandalSelect.innerHTML = `<option value="all">All Mandals</option>`;
    data.mandals.forEach((m) => mandalSelect.add(new Option(m, m)));
  } catch (err) {
    showApiError(err.message);
  }
}

function cleanDialNumber(numStr) {
  if (!numStr || numStr === NA) return "";
  const first = numStr.split(/[;,/]/)[0].trim();
  return first.replace(/[^\d+]/g, "");
}

function whatsappHref(numStr) {
  let digits = cleanDialNumber(numStr).replace(/\D/g, "");
  if (!digits) return "";
  if (digits.length === 10) digits = "91" + digits;
  return `https://wa.me/${digits}`;
}

function formatLocation(biz) {
  const parts = [];
  if (biz.town && biz.town !== NA) parts.push(biz.town);
  if (biz.mandal && biz.mandal !== NA && biz.mandal !== biz.town) parts.push(`${biz.mandal} Mandal`);
  if (!parts.length) return NA;
  return parts.join(", ");
}

function formatContactText(biz) {
  return [
    `Business Name: ${biz.business_name}`,
    `Category: ${biz.category}`,
    `Owner Name: ${biz.owner_name}`,
    `Phone: ${biz.phone}`,
    `WhatsApp: ${biz.whatsapp}`,
    `Email: ${biz.email}`,
    `Address: ${biz.address}`,
    `Town / Mandal: ${biz.town} / ${biz.mandal}`,
    `PIN Code: ${biz.pin_code}`,
    `Website: ${biz.website_url}`,
    `Google Maps: ${biz.google_maps_link}`,
    `Data Source: ${biz.data_source}`,
    `Last Verified: ${biz.last_verified_date}`,
  ].join("\n");
}

async function copyBusinessContact(biz) {
  try {
    await navigator.clipboard.writeText(formatContactText(biz));
    showToast(`Copied contact details for ${biz.business_name}`);
  } catch {
    showToast("Clipboard copy failed. Open View Details to copy manually.");
  }
}

async function loadBusinesses() {
  const tbody = document.getElementById("directoryTableBody");
  const summaryEl = document.getElementById("directorySummaryText");
  summaryEl.textContent = "Loading businesses...";
  tbody.innerHTML = `<tr><td colspan="8" class="empty-cell">Loading business records...</td></tr>`;

  try {
    const qs = buildFilterQuery(true);
    const data = await apiFetchJson(`/api/businesses?${qs}`);

    state.page = data.page;
    state.totalPages = data.total_pages;

    summaryEl.textContent =
      `Showing ${data.items.length} of ${data.total.toLocaleString()} matching businesses`;
    document.getElementById("paginationInfo").textContent =
      `Page ${data.page} of ${data.total_pages} (${data.total.toLocaleString()} total)`;
    document.getElementById("prevPageBtn").disabled = data.page <= 1;
    document.getElementById("nextPageBtn").disabled = data.page >= data.total_pages;

    if (!data.items.length) {
      tbody.innerHTML = `<tr><td colspan="8" class="empty-cell">No matching businesses found. Try clearing filters or importing records.</td></tr>`;
      return;
    }

    const startSerial = (data.page - 1) * data.per_page;
    tbody.innerHTML = "";

    data.items.forEach((biz, idx) => {
      const tr = document.createElement("tr");
      const serial = startSerial + idx + 1;

      const hasPhone = biz.phone && biz.phone !== NA;
      const hasWhatsapp = biz.whatsapp && biz.whatsapp !== NA;
      const hasWebsite = biz.website_url && biz.website_url !== NA;
      const hasMaps = biz.google_maps_link && biz.google_maps_link !== NA;

      const webPillClass =
        biz.website_available === "Yes"
          ? "pill-yes"
          : biz.website_available === "No"
          ? "pill-no"
          : "pill-unknown";

      tr.innerHTML = `
        <td>${serial}</td>
        <td>
          <div class="biz-name">${esc(biz.business_name)}</div>
          <div class="biz-sub">${esc(biz.address !== NA ? biz.address : biz.data_source)}</div>
        </td>
        <td><span class="category-chip">${iconFor(biz.category)} ${esc(biz.category)}</span></td>
        <td>${esc(formatLocation(biz))}</td>
        <td>${esc(biz.phone)}</td>
        <td>
          <span class="status-pill ${webPillClass}">${esc(biz.website_available)}</span>
          ${hasWebsite ? `<div class="biz-sub"><a href="${esc(biz.website_url)}" target="_blank" rel="noopener noreferrer">Open link</a></div>` : ""}
        </td>
        <td>
          ${hasMaps ? `<a class="btn btn-sm btn-outline" href="${esc(biz.google_maps_link)}" target="_blank" rel="noopener noreferrer">Map</a>` : `<span class="muted small">${NA}</span>`}
        </td>
        <td>
          <div class="action-group">
            ${hasPhone ? `<a class="btn btn-sm btn-emerald" href="tel:${esc(cleanDialNumber(biz.phone))}">Call</a>` : ""}
            ${hasWhatsapp ? `<a class="btn btn-sm btn-emerald" href="${esc(whatsappHref(biz.whatsapp))}" target="_blank" rel="noopener noreferrer">WhatsApp</a>` : ""}
            ${hasWebsite ? `<a class="btn btn-sm btn-outline" href="${esc(biz.website_url)}" target="_blank" rel="noopener noreferrer">Visit Website</a>` : ""}
            <button class="btn btn-sm btn-navy" data-action="view">View Details</button>
            <button class="btn btn-sm btn-outline" data-action="copy">Copy</button>
          </div>
        </td>
      `;

      tr.querySelector('[data-action="view"]').addEventListener("click", () => openDetailModal(biz));
      tr.querySelector('[data-action="copy"]').addEventListener("click", () => copyBusinessContact(biz));
      tbody.appendChild(tr);
    });
  } catch (err) {
    summaryEl.textContent = "Unable to load business directory.";
    tbody.innerHTML = `<tr><td colspan="8" class="empty-cell">Error loading businesses: ${esc(err.message)}</td></tr>`;
    document.getElementById("prevPageBtn").disabled = true;
    document.getElementById("nextPageBtn").disabled = true;
    showApiError(err.message);
  }
}

function openDetailModal(biz) {
  document.getElementById("modalBizTitle").textContent = biz.business_name;
  document.getElementById("modalBizCategory").textContent = `${iconFor(biz.category)} ${biz.category}`;

  const fields = [
    ["Owner Name", biz.owner_name],
    ["Business Category", biz.category],
    ["Business Phone Number", biz.phone],
    ["WhatsApp Business Number", biz.whatsapp],
    ["Business Email", biz.email],
    ["Town & Mandal", `${biz.town} / ${biz.mandal}`],
    ["PIN Code", biz.pin_code],
    ["Business Rating", biz.rating],
    ["Website Available", biz.website_available],
    ["Data Source", biz.data_source],
    ["Last Verified Date", biz.last_verified_date],
    ["Complete Address", biz.address, true],
    ["Website URL", biz.website_url, true, true],
    ["Google Maps Link", biz.google_maps_link, true, true],
    ["Social Media Links", biz.social_media_links, true],
  ];

  const body = document.getElementById("modalBody");
  body.innerHTML = `<div class="detail-grid">${fields
    .map(([label, val, full, isLink]) => {
      const safeVal = val || NA;
      const content =
        isLink && safeVal !== NA
          ? `<a href="${esc(safeVal)}" target="_blank" rel="noopener noreferrer">${esc(safeVal)}</a>`
          : esc(safeVal);
      return `<div class="detail-item ${full ? "full" : ""}">
        <span class="detail-label">${esc(label)}</span>
        <span class="detail-val">${content}</span>
      </div>`;
    })
    .join("")}</div>`;

  const footer = document.getElementById("modalFooter");
  footer.innerHTML = "";

  if (biz.phone && biz.phone !== NA) {
    const a = document.createElement("a");
    a.className = "btn btn-emerald";
    a.href = `tel:${cleanDialNumber(biz.phone)}`;
    a.textContent = "Call";
    footer.appendChild(a);
  }
  if (biz.whatsapp && biz.whatsapp !== NA) {
    const a = document.createElement("a");
    a.className = "btn btn-emerald";
    a.href = whatsappHref(biz.whatsapp);
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = "WhatsApp";
    footer.appendChild(a);
  }
  if (biz.website_url && biz.website_url !== NA) {
    const a = document.createElement("a");
    a.className = "btn btn-outline";
    a.href = biz.website_url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = "Visit Website";
    footer.appendChild(a);
  }
  const copyBtn = document.createElement("button");
  copyBtn.className = "btn btn-navy";
  copyBtn.textContent = "Copy Contact Details";
  copyBtn.addEventListener("click", () => copyBusinessContact(biz));
  footer.appendChild(copyBtn);

  document.getElementById("detailModal").hidden = false;
}

function closeDetailModal() {
  document.getElementById("detailModal").hidden = true;
}

async function loadSettings() {
  const el = document.getElementById("googleKeyStatus");
  try {
    const data = await apiFetchJson("/api/settings");
    if (data.google_places_configured) {
      el.textContent = `Google Places API Key configured (${data.google_places_key_masked})`;
    } else {
      el.textContent = "No Google Places API key configured. OpenStreetMap & CSV Import remain ready to use.";
    }
  } catch (err) {
    el.textContent = `Unable to load API configuration: ${err.message}`;
  }
}

async function pollCollectorStatus() {
  try {
    const data = await apiFetchJson("/api/collect/status");
    const active = data.active;
    const isServerless = Boolean(data.serverless_mode);

    document.getElementById("serverlessNotice").hidden = !isServerless;
    document.getElementById("startOsmBtn").disabled = isServerless;
    document.getElementById("startGoogleBtn").disabled = isServerless;
    document.getElementById("stopCollectBtn").disabled = isServerless;

    const isRunning = active.status === "running" || active.status === "stopping";
    const banner = document.getElementById("liveCollectorBanner");
    banner.hidden = !isRunning;
    if (isRunning) {
      document.getElementById("liveBannerText").textContent =
        `${active.source}: Fetching ${active.current_target} (${active.inserted} inserted)`;
      document.getElementById("liveBannerPct").textContent = `${active.progress_pct}%`;
    }

    document.getElementById("jobStatus").textContent = isServerless ? "external worker" : active.status || "idle";
    document.getElementById("jobFetched").textContent = active.fetched || 0;
    document.getElementById("jobInserted").textContent = active.inserted || 0;
    document.getElementById("jobDuplicates").textContent = active.duplicates || 0;
    document.getElementById("jobProgressBar").style.width = `${active.progress_pct || 0}%`;
    document.getElementById("jobTargetLabel").textContent = isServerless
      ? "Run `python collect_worker.py` externally to sync new batches to Supabase."
      : active.current_target
      ? `Current target: ${active.current_target}`
      : "Waiting for collection job...";
    document.getElementById("jobLogBox").textContent =
      active.logs && active.logs.length ? active.logs.join("\n") : "No active logs yet.";

    const runsBody = document.getElementById("runsTableBody");
    if (!data.recent_runs.length) {
      runsBody.innerHTML = `<tr><td colspan="8" class="empty-cell">No runs recorded yet.</td></tr>`;
    } else {
      runsBody.innerHTML = data.recent_runs
        .map(
          (r) => `<tr>
            <td>${esc(r.source)}</td>
            <td>${esc(r.scope)}</td>
            <td>${esc(r.status)}</td>
            <td>${r.fetched_count}</td>
            <td>${r.inserted_count}</td>
            <td>${r.updated_count}</td>
            <td>${r.duplicate_count}</td>
            <td>${esc(r.started_at)}</td>
          </tr>`
        )
        .join("");
    }

    if (isRunning || (active.inserted > 0 && state.lastTotalCount !== active.inserted)) {
      state.lastTotalCount = active.inserted;
      loadDashboard();
      loadBusinesses();
    }

    clearTimeout(state.pollTimer);
    if (!isServerless) {
      state.pollTimer = setTimeout(pollCollectorStatus, isRunning ? 2500 : 12000);
    }
  } catch (err) {
    document.getElementById("jobStatus").textContent = "error";
    document.getElementById("jobTargetLabel").textContent = `Status check failed: ${err.message}`;
  }
}

function wireEvents() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.getElementById("navToggle").addEventListener("click", () => {
    const links = document.getElementById("navLinks");
    const open = links.classList.toggle("open");
    document.getElementById("navToggle").setAttribute("aria-expanded", String(open));
  });

  document.getElementById("retryAllBtn").addEventListener("click", () => {
    init();
  });

  document.getElementById("dashGoDirectoryBtn").addEventListener("click", () => switchTab("directory"));
  document.getElementById("dashRefreshBtn").addEventListener("click", () => {
    loadDashboard();
    showToast("Refreshing dashboard...");
  });

  let searchDebounce = null;
  document.getElementById("searchInput").addEventListener("input", (e) => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      state.filters.q = e.target.value.trim();
      state.page = 1;
      loadBusinesses();
    }, 220);
  });

  [
    ["filterCategory", "category"],
    ["filterTown", "town"],
    ["filterMandal", "mandal"],
    ["filterPhone", "phone_available"],
    ["filterWebsite", "website_available"],
  ].forEach(([elId, key]) => {
    document.getElementById(elId).addEventListener("change", (e) => {
      state.filters[key] = e.target.value;
      state.page = 1;
      loadBusinesses();
    });
  });

  document.getElementById("perPageSelect").addEventListener("change", (e) => {
    state.perPage = parseInt(e.target.value, 10) || 25;
    state.page = 1;
    loadBusinesses();
  });

  document.getElementById("resetFiltersBtn").addEventListener("click", () => {
    state.filters = {
      q: "",
      category: "all",
      town: "all",
      mandal: "all",
      phone_available: "all",
      website_available: "all",
    };
    document.getElementById("searchInput").value = "";
    document.getElementById("filterCategory").value = "all";
    document.getElementById("filterTown").value = "all";
    document.getElementById("filterMandal").value = "all";
    document.getElementById("filterPhone").value = "all";
    document.getElementById("filterWebsite").value = "all";
    state.page = 1;
    loadBusinesses();
  });

  document.getElementById("prevPageBtn").addEventListener("click", () => {
    if (state.page > 1) {
      state.page -= 1;
      loadBusinesses();
    }
  });
  document.getElementById("nextPageBtn").addEventListener("click", () => {
    if (state.page < state.totalPages) {
      state.page += 1;
      loadBusinesses();
    }
  });

  document.getElementById("exportAllBtn").addEventListener("click", () => {
    window.location.href = "/api/export/csv";
  });
  document.getElementById("exportFilteredBtn").addEventListener("click", () => {
    const qs = buildFilterQuery(false);
    window.location.href = `/api/export/csv?${qs}`;
  });
  document.getElementById("exportNoWebBtn").addEventListener("click", () => {
    window.location.href = "/api/export/csv?website_available=without_confirmed";
  });

  document.getElementById("startOsmBtn").addEventListener("click", async () => {
    const scope = document.getElementById("osmScopeSelect").value;
    const town = document.getElementById("osmTownSelect").value;
    try {
      const data = await apiFetchJson("/api/collect/osm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scope, town }),
      });
      showToast(data.message || "Collection request sent");
      pollCollectorStatus();
    } catch (err) {
      showToast(err.message);
    }
  });

  const stopAction = async () => {
    try {
      await apiFetchJson("/api/collect/stop", { method: "POST" });
      showToast("Stop requested for active collection job");
      pollCollectorStatus();
    } catch (err) {
      showToast(err.message);
    }
  };
  document.getElementById("stopCollectBtn").addEventListener("click", stopAction);
  document.getElementById("bannerStopBtn").addEventListener("click", stopAction);

  document.getElementById("dedupeBtn").addEventListener("click", async () => {
    try {
      const data = await apiFetchJson("/api/deduplicate", { method: "POST" });
      showToast(`Duplicate check complete: ${data.removed} duplicate(s) removed`);
      loadDashboard();
      loadBusinesses();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("saveGoogleKeyBtn").addEventListener("click", async () => {
    const key = document.getElementById("googleApiKeyInput").value.trim();
    try {
      const data = await apiFetchJson("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ google_places_api_key: key }),
      });
      if (data.saved) {
        document.getElementById("googleApiKeyInput").value = "";
        showToast(data.google_places_configured ? "Google Places API Key saved" : "API Key cleared");
        loadSettings();
      }
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("startGoogleBtn").addEventListener("click", async () => {
    const town = document.getElementById("googleTownSelect").value;
    const category = document.getElementById("googleCategorySelect").value;
    try {
      const data = await apiFetchJson("/api/collect/google", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ town, category }),
      });
      showToast(data.message || "Google Places collection requested");
      pollCollectorStatus();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("uploadCsvBtn").addEventListener("click", async () => {
    const input = document.getElementById("csvFileInput");
    if (!input.files.length) {
      showToast("Please choose a CSV file first");
      return;
    }
    const formData = new FormData();
    formData.append("file", input.files[0]);
    const box = document.getElementById("csvImportResult");
    box.hidden = false;
    box.textContent = "Importing CSV...";
    try {
      const data = await apiFetchJson("/api/import/csv", { method: "POST", body: formData });
      const s = data.summary;
      box.textContent = `Imported ${s.inserted} new, updated ${s.updated}, skipped ${s.duplicates} duplicates, ${s.skipped} empty rows.`;
      loadDashboard();
      loadBusinesses();
      loadFilterOptions();
    } catch (err) {
      box.textContent = `Import error: ${err.message}`;
    }
  });

  document.getElementById("closeModalBtn").addEventListener("click", closeDetailModal);
  document.getElementById("detailModal").addEventListener("click", (e) => {
    if (e.target.id === "detailModal") closeDetailModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDetailModal();
  });
}

async function init() {
  clearApiError();
  await Promise.all([loadFilterOptions(), loadDashboard(), loadBusinesses(), loadSettings()]);
  pollCollectorStatus();
}

wireEvents();
init();
