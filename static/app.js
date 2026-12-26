const state = {
  token: localStorage.getItem("twiggy_token") || "",
  user: null,
  orderSource: null,
  activeGroupId: "",
  latestOrders: [],
  isSending: false,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(message, type = "info") {
  const container = $("toast-container");
  if (!container) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

function authHeaders() {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${state.token}`,
  };
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { ...(options.headers || {}), ...(state.token ? { Authorization: `Bearer ${state.token}` } : {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

function setToken(token) {
  state.token = token;
  if (token) localStorage.setItem("twiggy_token", token);
  else localStorage.removeItem("twiggy_token");
  updateMcpPanel();
}

function openModal(id) { $(id).classList.remove("hidden"); }
function closeModal(id) { $(id).classList.add("hidden"); }

document.querySelectorAll("[data-close]").forEach((btn) => {
  btn.addEventListener("click", () => closeModal(btn.dataset.close));
});

// Multi-page navigation
function navigateTo(pageName) {
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.page === pageName);
  });
  document.querySelectorAll(".page-view").forEach((view) => {
    view.classList.toggle("active", view.id === `page-${pageName}`);
  });
  if (pageName === "explore" && state.token) {
    loadRestaurants();
  }
  if (pageName === "mcp") {
    updateMcpPanel();
    populateProfileForm();
    loadPreferences();
  }
  if (pageName === "orders") {
    renderFullOrders(state.latestOrders);
  }
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => navigateTo(btn.dataset.page));
});

// Auth tabs
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    ["login", "signup", "quick"].forEach((name) => {
      $(`${name}-form`).classList.toggle("hidden", tab.dataset.tab !== name);
    });
    $("auth-error").textContent = "";
  });
});

$("btn-auth").addEventListener("click", () => openModal("auth-modal"));
$("btn-logout").addEventListener("click", async () => {
  if (state.token) {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  }
  setToken("");
  state.user = null;
  state.latestOrders = [];
  if (state.orderSource) state.orderSource.close();
  renderAuthUI();
  renderCart({ items: [] });
  renderOrders([]);
  renderFullOrders([]);
  if ($("explore-grid")) {
    $("explore-grid").innerHTML = `<div class="luxury-card empty-card"><p class="muted">Sign in to explore the Dining Collection with personalized ETAs and safety badges.</p></div>`;
  }
  showToast("Signed out cleanly.", "info");
});

function updateMcpPanel() {
  if ($("mcp-url")) $("mcp-url").textContent = `${window.location.origin}/mcp`;
  if ($("mcp-token-display")) {
    $("mcp-token-display").textContent = state.token
      ? "Active Bearer token ready (hidden for security — click Copy Bearer Token)"
      : "(sign in to generate a token)";
  }
}

if ($("btn-copy-endpoint")) {
  $("btn-copy-endpoint").addEventListener("click", async () => {
    await navigator.clipboard.writeText(`${window.location.origin}/mcp`);
    $("btn-copy-endpoint").textContent = "Copied!";
    setTimeout(() => ($("btn-copy-endpoint").textContent = "Copy Endpoint"), 1500);
  });
}

if ($("btn-hero-start")) {
  $("btn-hero-start").addEventListener("click", () => {
    if (!state.token) openModal("auth-modal");
    else $("chat-input").focus();
  });
}
if ($("btn-hero-explore")) {
  $("btn-hero-explore").addEventListener("click", () => navigateTo("explore"));
}

function populateProfileForm() {
  if (!state.user) return;
  $("prof-name").value = state.user.name || "";
  $("prof-city").value = state.user.city || "Bengaluru";
  $("prof-diet").value = state.user.diet || "veg";
  $("prof-address").value = state.user.address || "";
  $("prof-allergens").value = (state.user.allergens || []).join(", ");
  $("prof-budget").value = state.user.default_budget || 500;
}

$("btn-copy-token").addEventListener("click", async () => {
  if (!state.token) {
    openModal("auth-modal");
    return;
  }
  await navigator.clipboard.writeText(state.token);
  $("btn-copy-token").textContent = "Copied!";
  setTimeout(() => ($("btn-copy-token").textContent = "Copy Bearer Token"), 1500);
});

$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("auth-error").textContent = "";
  try {
    const data = await api("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: $("login-email").value,
        password: $("login-password").value,
      }),
    });
    setToken(data.token);
    closeModal("auth-modal");
    await bootstrapUser();
  } catch (err) {
    $("auth-error").textContent = err.message;
  }
});

$("signup-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("auth-error").textContent = "";
  try {
    const allergens = $("signup-allergens").value.split(",").map((s) => s.trim()).filter(Boolean);
    const data = await api("/api/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: $("signup-name").value,
        email: $("signup-email").value,
        password: $("signup-password").value,
        city: $("signup-city").value,
        diet: $("signup-diet").value,
        address: $("signup-address").value || null,
        allergens,
        default_budget: Number($("signup-budget").value || 500),
      }),
    });
    setToken(data.token);
    closeModal("auth-modal");
    await bootstrapUser();
  } catch (err) {
    $("auth-error").textContent = err.message;
  }
});

$("quick-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("auth-error").textContent = "";
  try {
    const allergens = $("quick-allergens").value.split(",").map((s) => s.trim()).filter(Boolean);
    const data = await api("/api/eval/token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        city: $("quick-city").value,
        diet: $("quick-diet").value,
        allergens,
        budget: Number($("quick-budget").value || 500),
      }),
    });
    setToken(data.token);
    closeModal("auth-modal");
    await bootstrapUser();
  } catch (err) {
    $("auth-error").textContent = err.message;
  }
});

$("profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.token) {
    openModal("auth-modal");
    return;
  }
  try {
    const allergens = $("prof-allergens").value.split(",").map((s) => s.trim()).filter(Boolean);
    const data = await api("/api/profile", {
      method: "PUT",
      headers: authHeaders(),
      body: JSON.stringify({
        name: $("prof-name").value,
        city: $("prof-city").value,
        diet: $("prof-diet").value,
        address: $("prof-address").value,
        allergens,
        default_budget: Number($("prof-budget").value || 500),
      }),
    });
    state.user = data.user;
    renderAuthUI();
    await savePreferences();
    await refreshCart();
    showToast("Guest profile, guardrails & preferences saved.", "success");
  } catch (err) {
    showToast(err.message, "error");
  }
});

function renderAuthUI() {
  const loggedIn = Boolean(state.user);
  $("user-badge").classList.toggle("hidden", !loggedIn);
  $("btn-logout").classList.toggle("hidden", !loggedIn);
  $("btn-auth").classList.toggle("hidden", loggedIn);
  if (loggedIn) {
    $("badge-name").textContent = state.user.name;
    const allerg = state.user.allergens?.length ? ` • No ${state.user.allergens.join(", ")}` : "";
    $("badge-meta").textContent = `${state.user.city} • ${state.user.diet.toUpperCase()}${allerg}`;
  }
  updateMcpPanel();
  populateProfileForm();
}

async function loadPreferences() {
  if (!state.token) return;
  try {
    const pref = await api("/api/preferences");
    if ($("pref-mem-enabled")) $("pref-mem-enabled").checked = pref.memory_enabled !== false;
    if ($("pref-cuisines")) $("pref-cuisines").value = (pref.favorite_cuisines || []).join(", ");
    if ($("pref-spice")) $("pref-spice").value = pref.preferred_spice_level || "";
    if ($("pref-learned")) {
      const favs = (pref.favorite_restaurants || []).map(([n, c]) => `${n} (${c}x)`).join(", ");
      $("pref-learned").textContent = pref.past_orders_count
        ? `Learned from ${pref.past_orders_count} order(s): ${favs || "building profile"}`
        : "No past orders yet. Preferences will adapt as you order.";
    }
  } catch {}
}

async function savePreferences() {
  if (!state.token) return;
  const cuisines = ($("pref-cuisines")?.value || "").split(",").map((s) => s.trim()).filter(Boolean);
  const spiceRaw = $("pref-spice")?.value;
  await api("/api/preferences", {
    method: "PUT",
    headers: authHeaders(),
    body: JSON.stringify({
      memory_enabled: Boolean($("pref-mem-enabled")?.checked),
      favorite_cuisines: cuisines,
      preferred_spice_level: spiceRaw ? Number(spiceRaw) : null,
    }),
  });
  await loadPreferences();
}

async function bootstrapUser() {
  if (!state.token) {
    renderAuthUI();
    return;
  }
  try {
    const data = await api("/api/profile");
    state.user = data.user;
    renderAuthUI();
    await Promise.all([refreshCart(), refreshChatHistory(), loadPreferences()]);
    connectOrderStream();
  } catch {
    setToken("");
    state.user = null;
    renderAuthUI();
  }
}

// --- Explore Restaurants & Menus ---

function hashId(str) {
  let h = 0;
  const s = String(str || "");
  for (let i = 0; i < s.length; i++) {
    h = (h * 31 + s.charCodeAt(i)) >>> 0;
  }
  return h;
}

const RESTAURANT_GALLERY = [
  "/static/images/rest_01.jpg", "/static/images/rest_02.jpg", "/static/images/rest_03.jpg",
  "/static/images/rest_04.jpg", "/static/images/rest_05.jpg", "/static/images/rest_06.jpg",
  "/static/images/rest_07.jpg", "/static/images/rest_08.jpg", "/static/images/rest_09.jpg",
  "/static/images/rest_10.jpg", "/static/images/rest_11.jpg", "/static/images/rest_12.jpg",
  "/static/images/rest_13.jpg", "/static/images/rest_14.jpg", "/static/images/rest_15.jpg",
  "/static/images/rest_16.jpg", "/static/images/rest_17.jpg", "/static/images/rest_18.jpg",
  "/static/images/rest_19.jpg", "/static/images/rest_20.jpg", "/static/images/interior_south_indian.jpg",
  "/static/images/interior_north_indian.jpg", "/static/images/interior_asian.jpg",
  "/static/images/interior_bistro.jpg", "/static/images/hero_dining.jpg"
];

function restaurantImageFor(r, usedSet = null) {
  const c = (r.cuisine || "").toLowerCase();
  const idx = hashId(r.id || r.name);
  let preferred;
  if (c.includes("south")) {
    preferred = ["/static/images/interior_south_indian.jpg", "/static/images/rest_15.jpg", "/static/images/rest_08.jpg", "/static/images/rest_17.jpg"];
  } else if (c.includes("chinese") || c.includes("asian")) {
    preferred = ["/static/images/interior_asian.jpg", "/static/images/rest_06.jpg", "/static/images/rest_12.jpg", "/static/images/rest_13.jpg"];
  } else if (c.includes("dessert") || c.includes("bakery")) {
    preferred = ["/static/images/rest_14.jpg", "/static/images/rest_09.jpg", "/static/images/rest_08.jpg", "/static/images/rest_02.jpg"];
  } else if (c.includes("healthy") || c.includes("salad")) {
    preferred = ["/static/images/rest_02.jpg", "/static/images/rest_19.jpg", "/static/images/rest_04.jpg", "/static/images/rest_20.jpg"];
  } else if (c.includes("seafood") || c.includes("coastal")) {
    preferred = ["/static/images/rest_03.jpg", "/static/images/rest_05.jpg", "/static/images/rest_01.jpg", "/static/images/rest_11.jpg"];
  } else if (c.includes("street") || c.includes("chaat")) {
    preferred = ["/static/images/rest_16.jpg", "/static/images/rest_15.jpg", "/static/images/rest_10.jpg", "/static/images/rest_19.jpg"];
  } else {
    preferred = ["/static/images/interior_north_indian.jpg", "/static/images/rest_01.jpg", "/static/images/rest_18.jpg", "/static/images/rest_07.jpg", "/static/images/rest_11.jpg"];
  }
  const ordered = [...preferred, ...RESTAURANT_GALLERY];
  const start = idx % preferred.length;
  const rotated = [...preferred.slice(start), ...preferred.slice(0, start), ...RESTAURANT_GALLERY.slice(idx % RESTAURANT_GALLERY.length), ...RESTAURANT_GALLERY.slice(0, idx % RESTAURANT_GALLERY.length)];
  if (usedSet) {
    for (const candidate of rotated) {
      if (!usedSet.has(candidate)) {
        usedSet.add(candidate);
        return candidate;
      }
    }
  }
  return ordered[idx % ordered.length];
}

const VEG_DISH_POOL = [
  "/static/images/dish_north_veg.jpg", "/static/images/dish_paneer_curry.jpg", "/static/images/dish_dal.jpg",
  "/static/images/dish_naan.jpg", "/static/images/dish_thali.jpg", "/static/images/dish_masala_dosa.jpg",
  "/static/images/dish_idli.jpg", "/static/images/dish_vada.jpg", "/static/images/dish_upma.jpg",
  "/static/images/dish_lemon_rice.jpg", "/static/images/dish_paneer_tikka.jpg", "/static/images/dish_veg_biryani.jpg",
  "/static/images/dish_pav_bhaji.jpg", "/static/images/dish_vada_pav.jpg", "/static/images/dish_bhel_puri.jpg",
  "/static/images/dish_pani_puri.jpg", "/static/images/dish_dabeli.jpg", "/static/images/dish_chole.jpg",
  "/static/images/dish_paratha.jpg", "/static/images/dish_jeera_rice.jpg", "/static/images/dish_manchurian.jpg",
  "/static/images/dish_khichdi.jpg", "/static/images/dish_healthy.jpg", "/static/images/dish_street_food.jpg",
  "/static/images/dish_gulab_jamun.jpg", "/static/images/dish_dessert.jpg", "/static/images/dish_brownie.jpg",
  "/static/images/dish_custard.jpg", "/static/images/dish_chikki.jpg", "/static/images/dish_chinese.jpg"
];

const NONVEG_DISH_POOL = [
  "/static/images/dish_nonveg_biryani.jpg", "/static/images/dish_chicken_curry.jpg", "/static/images/dish_chettinad.jpg",
  "/static/images/dish_kathi_roll.jpg", "/static/images/dish_kung_pao.jpg", "/static/images/dish_fish_fry.jpg",
  "/static/images/dish_prawn_curry.jpg", "/static/images/dish_crab.jpg", "/static/images/dish_seafood.jpg",
  "/static/images/dish_north_nonveg.jpg", "/static/images/dish_fried_rice.jpg"
];

function dishImageFor(name, vegType, dishId = "", usedSet = null) {
  const n = (name || "").toLowerCase();
  const isVeg = vegType === "veg";
  const idx = hashId(dishId || name);
  let primary = null;

  if (vegType === "egg" || n.includes("egg") || n.includes("omelette")) {
    primary = n.includes("fried rice") ? "/static/images/dish_fried_rice.jpg" : "/static/images/dish_egg.jpg";
  } else if (n.includes("gulab jamun") || n.includes("jamun")) {
    primary = "/static/images/dish_gulab_jamun.jpg";
  } else if (n.includes("rasmalai")) {
    primary = "/static/images/dish_dessert.jpg";
  } else if (n.includes("brownie") || n.includes("chocolate")) {
    primary = "/static/images/dish_brownie.jpg";
  } else if (n.includes("custard") || n.includes("fruit")) {
    primary = "/static/images/dish_custard.jpg";
  } else if (n.includes("chikki")) {
    primary = "/static/images/dish_chikki.jpg";
  } else if (n.includes("vada pav")) {
    primary = "/static/images/dish_vada_pav.jpg";
  } else if (n.includes("medu vada") || (n.includes("vada") && !n.includes("pav"))) {
    primary = "/static/images/dish_vada.jpg";
  } else if (n.includes("upma") || n.includes("pongal")) {
    primary = "/static/images/dish_upma.jpg";
  } else if (n.includes("lemon rice")) {
    primary = "/static/images/dish_lemon_rice.jpg";
  } else if (n.includes("jeera rice")) {
    primary = "/static/images/dish_jeera_rice.jpg";
  } else if (n.includes("idli")) {
    primary = "/static/images/dish_idli.jpg";
  } else if (n.includes("mysore") && n.includes("dosa")) {
    primary = "/static/images/dish_mysore_dosa.jpg";
  } else if (n.includes("dosa")) {
    primary = "/static/images/dish_masala_dosa.jpg";
  } else if (n.includes("pav bhaji")) {
    primary = "/static/images/dish_pav_bhaji.jpg";
  } else if (n.includes("bhel")) {
    primary = "/static/images/dish_bhel_puri.jpg";
  } else if (n.includes("pani puri")) {
    primary = "/static/images/dish_pani_puri.jpg";
  } else if (n.includes("dabeli")) {
    primary = "/static/images/dish_dabeli.jpg";
  } else if (n.includes("chaat") || n.includes("samosa")) {
    primary = "/static/images/dish_street_food.jpg";
  } else if (n.includes("chole") || n.includes("bhature")) {
    primary = "/static/images/dish_chole.jpg";
  } else if (n.includes("paratha")) {
    primary = "/static/images/dish_paratha.jpg";
  } else if (n.includes("khichdi")) {
    primary = "/static/images/dish_khichdi.jpg";
  } else if (n.includes("manchurian")) {
    primary = "/static/images/dish_manchurian.jpg";
  } else if (n.includes("fried rice")) {
    primary = "/static/images/dish_fried_rice.jpg";
  } else if (n.includes("chilli paneer")) {
    primary = "/static/images/dish_chilli_paneer.jpg";
  } else if (n.includes("noodle") || n.includes("hakka")) {
    primary = "/static/images/dish_chinese.jpg";
  } else if (n.includes("kathi roll") || n.includes("roll")) {
    primary = isVeg ? "/static/images/dish_paratha.jpg" : "/static/images/dish_kathi_roll.jpg";
  } else if (n.includes("kung pao")) {
    primary = isVeg ? "/static/images/dish_manchurian.jpg" : "/static/images/dish_kung_pao.jpg";
  } else if (n.includes("chettinad")) {
    primary = isVeg ? "/static/images/dish_north_veg.jpg" : "/static/images/dish_chettinad.jpg";
  } else if (n.includes("butter chicken")) {
    primary = isVeg ? "/static/images/dish_paneer_curry.jpg" : "/static/images/dish_chicken_curry.jpg";
  } else if (n.includes("fish")) {
    primary = isVeg ? "/static/images/dish_paneer_tikka.jpg" : "/static/images/dish_fish_fry.jpg";
  } else if (n.includes("prawn")) {
    primary = isVeg ? "/static/images/dish_paneer_tikka.jpg" : "/static/images/dish_prawn_curry.jpg";
  } else if (n.includes("crab")) {
    primary = isVeg ? "/static/images/dish_paneer_tikka.jpg" : "/static/images/dish_crab.jpg";
  } else if (n.includes("paneer biryani")) {
    primary = "/static/images/dish_paneer_biryani.jpg";
  } else if (n.includes("mutton biryani")) {
    primary = "/static/images/dish_mutton_biryani.jpg";
  } else if (n.includes("biryani") || n.includes("pulao")) {
    primary = isVeg ? "/static/images/dish_veg_biryani.jpg" : "/static/images/dish_nonveg_biryani.jpg";
  } else if (n.includes("thali") || n.includes("meal") || n.includes("platter")) {
    primary = "/static/images/dish_thali.jpg";
  } else if (n.includes("dal") || n.includes("rajma") || n.includes("kadhi")) {
    primary = "/static/images/dish_dal.jpg";
  } else if (n.includes("naan") || n.includes("roti") || n.includes("kulcha")) {
    primary = "/static/images/dish_naan.jpg";
  } else if (n.includes("grilled chicken bowl") || n.includes("chicken bowl")) {
    primary = isVeg ? "/static/images/dish_healthy.jpg" : "/static/images/dish_chicken_bowl.jpg";
  } else if (n.includes("paneer tikka salad")) {
    primary = "/static/images/dish_paneer_tikka.jpg";
  } else if (n.includes("salad") || n.includes("quinoa") || n.includes("bowl")) {
    primary = isVeg ? "/static/images/dish_healthy.jpg" : "/static/images/dish_chicken_bowl.jpg";
  } else if (n.includes("paneer")) {
    primary = (n.includes("tikka") || n.includes("tandoor") || n.includes("grill"))
      ? "/static/images/dish_paneer_tikka.jpg"
      : (n.includes("kadai") ? "/static/images/dish_kadai_paneer.jpg" : "/static/images/dish_paneer_curry.jpg");
  } else {
    primary = isVeg ? VEG_DISH_POOL[idx % VEG_DISH_POOL.length] : NONVEG_DISH_POOL[idx % NONVEG_DISH_POOL.length];
  }

  return primary;
}

async function loadRestaurants() {
  if (!state.token) {
    $("explore-grid").innerHTML = `<div class="glass-panel empty-card"><p class="muted">Sign in to browse personalized restaurants and ETAs.</p></div>`;
    return;
  }
  $("explore-grid").innerHTML = Array.from({ length: 6 }, () => `<div class="skeleton-card"></div>`).join("");
  const params = new URLSearchParams();
  if ($("exp-city").value) params.set("city", $("exp-city").value);
  if ($("exp-cuisine").value) params.set("cuisine", $("exp-cuisine").value);
  if ($("exp-query").value.trim()) params.set("query", $("exp-query").value.trim());
  if ($("exp-max-price").value) params.set("max_price", $("exp-max-price").value);
  if ($("exp-min-rating")?.value) params.set("min_rating", $("exp-min-rating").value);
  if ($("exp-max-eta").value) params.set("max_eta_minutes", $("exp-max-eta").value);
  if ($("exp-veg").checked) params.set("veg_only", "true");
  params.set("limit", "24");

  try {
    const data = await api(`/api/restaurants?${params.toString()}`);
    renderRestaurants(data.restaurants || []);
  } catch (err) {
    $("explore-grid").innerHTML = `<div class="glass-panel empty-card"><p class="error-text">${escapeHtml(err.message)}</p></div>`;
  }
}

let latestRestaurants = [];

function renderRestaurants(list) {
  latestRestaurants = list || [];
  const sortMode = $("exp-sort")?.value || "rating";
  const sorted = [...latestRestaurants].sort((a, b) => {
    if (sortMode === "eta") return a.estimated_eta_minutes - b.estimated_eta_minutes;
    if (sortMode === "price") return a.price_band - b.price_band;
    return b.rating - a.rating;
  });

  const grid = $("explore-grid");
  if (!sorted.length) {
    grid.innerHTML = `<div class="luxury-card empty-card"><p class="muted">No matching kitchens found for your filters.</p></div>`;
    return;
  }
  const usedRestImgs = new Set();
  grid.innerHTML = sorted.map((r) => `
    <article class="rest-card luxury-card">
      <div class="rest-img-wrap">
        <img src="${restaurantImageFor(r, usedRestImgs)}" alt="${escapeHtml(r.name)} dining room" class="rest-img" loading="lazy" onerror="this.onerror=null;this.src='/static/images/hero_dining.jpg'" />
        <span class="rest-status-tag">${r.is_open ? "Open Now" : "Closed"}</span>
      </div>
      <div class="rest-body">
        <div>
          <div class="rest-top">
            <div>
              <h3>${escapeHtml(r.name)}</h3>
              <p class="muted" style="margin-top:2px;">${escapeHtml(r.cuisine)} &bull; ${escapeHtml(r.city)} &bull; ${"₹".repeat(Math.max(1, Number(r.price_band || 2)))}</p>
            </div>
            <span class="rating-pill">★ ${Number(r.rating).toFixed(1)}</span>
          </div>
          <p class="muted" style="font-size:12px;margin-top:8px;">${escapeHtml(r.description)}</p>
        </div>
        <div>
          <div class="tag-row" style="margin-bottom:12px;">
            <span class="tag">ETA ~${Number(r.estimated_eta_minutes)}m</span>
            <span class="tag">${Number(r.matching_safe_dishes_count)} safe dishes</span>
            <span class="tag">${escapeHtml(r.open_hours)}</span>
          </div>
          <button class="btn btn-gold full-width" onclick="openRestaurantMenu('${escapeHtml(r.id)}')">Explore Menu</button>
        </div>
      </div>
    </article>
  `).join("");
}

$("explore-filter-form").addEventListener("submit", (e) => {
  e.preventDefault();
  loadRestaurants();
});

if ($("exp-sort")) {
  $("exp-sort").addEventListener("change", () => renderRestaurants(latestRestaurants));
}

document.querySelectorAll(".cuisine-pill").forEach((pill) => {
  pill.addEventListener("click", () => {
    document.querySelectorAll(".cuisine-pill").forEach((p) => p.classList.remove("active"));
    pill.classList.add("active");
    if ($("exp-cuisine")) $("exp-cuisine").value = pill.dataset.cuisine || "";
    loadRestaurants();
  });
});

let currentMenuDishes = {};

window.openRestaurantMenu = async (restaurantId) => {
  try {
    const data = await api(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu`);
    const r = data.restaurant;
    $("menu-rest-name").textContent = r.name;
    $("menu-rest-meta").textContent = `${r.cuisine} • ${r.city} • ★ ${r.rating} • ${r.is_open ? "Open" : "Closed"} • Travel ~${r.travel_minutes}m`;
    currentMenuDishes = {};
    const seenDishKeys = new Set();
    const uniqueDishes = [];
    for (const d of (data.dishes || [])) {
      currentMenuDishes[d.id] = d;
      const baseName = (d.name || "").replace(/\s*\([^)]*\)\s*/g, "").trim().toLowerCase();
      const key = `${baseName}|${d.veg_type || ""}`;
      if (!seenDishKeys.has(key)) {
        seenDishKeys.add(key);
        uniqueDishes.push(d);
      }
    }
    $("menu-dishes-list").innerHTML = uniqueDishes.map((d) => {
      const safe = d.safe_for_user;
      const imgUrl = dishImageFor(d.name, d.veg_type, d.id);
      const reason = !d.diet_ok
        ? `Incompatible with ${state.user?.diet} diet`
        : d.allergen_conflicts?.length
          ? `Contains allergen: ${d.allergen_conflicts.join(", ")}`
          : d.jain_friendly
            ? "Jain & Vegetarian Verified"
            : "Verified Safe for Your Profile";
      const allergText = d.allergens?.length ? `Allergens: ${d.allergens.join(", ")}` : "No declared allergens";
      return `
        <article class="dish-card ${safe ? "" : "unsafe"}">
          <img src="${imgUrl}" alt="${escapeHtml(d.name)}" class="dish-img" loading="lazy" onerror="this.onerror=null;this.src='/static/images/dish_north_veg.jpg'" onclick="openDishDetail('${escapeHtml(d.id)}')" />
          <div class="dish-body">
            <div>
              <div style="display:flex;justify-content:space-between;gap:8px;">
                <strong style="cursor:pointer;" onclick="openDishDetail('${escapeHtml(d.id)}')">${escapeHtml(d.name)}</strong>
                <strong>₹${Number(d.price)}</strong>
              </div>
              <div class="muted" style="font-size:12px;margin-top:2px;">
                ${escapeHtml(d.veg_type).toUpperCase()} &bull; Spice ${Number(d.spice_level)}/5 &bull; ETA ${Number(d.eta_minutes)}m
              </div>
              <div class="muted" style="font-size:11px;margin-top:2px;">${escapeHtml(allergText)}</div>
              <div class="${safe ? "safety-ok" : "safety-bad"}" style="margin-top:4px;">${escapeHtml(reason)}</div>
            </div>
            <button
              class="btn btn-sm ${safe ? "btn-gold" : "btn-ghost"}"
              onclick="addDishFromExplore('${escapeHtml(d.id)}')"
            >${safe ? "Add to Cart" : "Try Add (Guardrail)"}</button>
          </div>
        </article>
      `;
    }).join("");
    openModal("menu-drawer");
  } catch (err) {
    alert(err.message);
  }
};

window.openDishDetail = (dishId) => {
  const d = currentMenuDishes[dishId];
  if (!d) return;
  $("dish-detail-name").textContent = d.name;
  $("dish-detail-img").src = dishImageFor(d.name, d.veg_type, d.id);
  $("dish-detail-img").alt = d.name;
  const allerg = d.allergens?.length ? d.allergens.join(", ") : "None";
  $("dish-detail-body").innerHTML = `
    <div style="display:flex;justify-content:space-between;font-size:16px;">
      <span>${escapeHtml(d.veg_type).toUpperCase()} ${d.jain_friendly ? "• Jain Friendly" : ""}</span>
      <strong>₹${Number(d.price)}</strong>
    </div>
    <div class="muted">Spice Level: ${Number(d.spice_level)} / 5 &bull; Prep: ${Number(d.prep_minutes)}m &bull; Total ETA: ${Number(d.eta_minutes)}m &bull; ★ ${Number(d.rating).toFixed(1)}</div>
    <div class="muted">Declared Allergens: ${escapeHtml(allerg)}</div>
    <button class="btn btn-gold full-width" onclick="closeModal('dish-detail-modal'); addDishFromExplore('${escapeHtml(d.id)}')">Add to Private Cart</button>
  `;
  openModal("dish-detail-modal");
};

window.addDishFromExplore = async (dishId) => {
  try {
    const cart = await api("/api/cart/items", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
    });
    renderCart(cart);
    closeModal("menu-drawer");
    navigateTo("chat");
  } catch (err) {
    alert(err.message);
  }
};

// --- Cart rendering & actions ---
async function refreshCart() {
  if (!state.token) return;
  const cart = await api("/api/cart");
  renderCart(cart);
}

function renderCart(cart) {
  const body = $("cart-body");
  const mobileBody = $("mobile-cart-body");
  const mobileBar = $("mobile-cart-bar");
  const hasItems = Boolean(cart.items && cart.items.length > 0);
  $("btn-clear-cart").classList.toggle("hidden", !hasItems);
  if (mobileBar) mobileBar.classList.toggle("hidden", !hasItems);

  if (!hasItems) {
    const emptyHtml = `<p class="muted">Your cart is empty.</p>`;
    body.innerHTML = emptyHtml;
    if (mobileBody) mobileBody.innerHTML = emptyHtml;
    return;
  }

  if ($("mobile-cart-summary")) {
    $("mobile-cart-summary").textContent = `View Cart (${Number(cart.item_count)} item${cart.item_count > 1 ? "s" : ""}) • ₹${Number(cart.total_amount)}`;
  }

  let html = `<div class="muted" style="margin-bottom:8px;">From <strong>${escapeHtml(cart.restaurant_name)}</strong> &bull; ETA ${Number(cart.eta_minutes)} min</div>`;
  for (const item of cart.items) {
    const safeDishId = escapeHtml(item.dish_id);
    const thumb = dishImageFor(item.name, item.veg_type, item.dish_id || item.id);
    html += `
      <div class="cart-item">
        <div style="display:flex;align-items:center;gap:10px;min-width:0;">
          <img src="${thumb}" alt="${escapeHtml(item.name)}" class="cart-thumb" onerror="this.onerror=null;this.src='/static/images/dish_north_veg.jpg'" />
          <div style="min-width:0;">
            <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"><strong>${escapeHtml(item.name)}</strong></div>
            <div class="muted">₹${Number(item.unit_price)} &times; ${Number(item.quantity)} = ₹${Number(item.line_total)}</div>
          </div>
        </div>
        <div class="qty-controls">
          <button class="qty-btn" onclick="updateQty('${safeDishId}', ${Number(item.quantity) - 1})">-</button>
          <span>${Number(item.quantity)}</span>
          <button class="qty-btn" onclick="updateQty('${safeDishId}', ${Number(item.quantity) + 1})">+</button>
        </div>
      </div>`;
  }

  if (cart.exceeds_high_value_threshold) {
    html += `<div class="warning-banner">High-value order (&gt; ₹2,000). Explicit re-confirmation required.</div>`;
  }

  const fee = Number(cart.delivery_fee || 0);
  const sub = Number(cart.subtotal || cart.total_amount);
  const budget = state.user?.default_budget ? Number(state.user.default_budget) : null;
  const remaining = budget !== null ? budget - Number(cart.total_amount) : null;
  const budgetHtml = remaining !== null
    ? `<div class="budget-pill ${remaining < 0 ? "over" : ""}"><span>${remaining >= 0 ? "Budget Remaining" : "Over Default Budget"}</span><strong>₹${Math.abs(remaining)}</strong></div>`
    : "";

  html += `
    ${budgetHtml}
    <div class="cart-summary">
      <div style="display:flex;justify-content:space-between;" class="muted">
        <span>Subtotal</span><span>₹${sub}</span>
      </div>
      <div style="display:flex;justify-content:space-between;" class="muted">
        <span>Delivery Fee</span><span>${fee === 0 ? "FREE" : "₹" + fee}</span>
      </div>
      <div style="display:flex;justify-content:space-between;">
        <span>Total</span><strong>₹${Number(cart.total_amount)}</strong>
      </div>
      <button class="btn btn-primary btn-glow full-width" onclick="checkoutFromCart()">Preview &amp; Place Order</button>
    </div>`;
  body.innerHTML = html;
  if (mobileBody) mobileBody.innerHTML = html;
}

if ($("btn-open-mobile-cart")) {
  $("btn-open-mobile-cart").addEventListener("click", () => openModal("mobile-cart-modal"));
}

window.updateQty = async (dishId, newQty) => {
  try {
    const cart = await api(`/api/cart/items/${encodeURIComponent(dishId)}`, {
      method: "PUT",
      headers: authHeaders(),
      body: JSON.stringify({ quantity: Math.max(0, newQty) }),
    });
    renderCart(cart);
  } catch (err) {
    alert(err.message);
  }
};

let pendingPreviewData = null;

window.checkoutFromCart = async () => {
  try {
    const preview = await api("/api/orders/preview", { method: "POST" });
    pendingPreviewData = preview;
    $("confirm-summary-body").innerHTML = `
      <div><strong>${escapeHtml(preview.restaurant_name)}</strong> &bull; ETA ~${Number(preview.eta_minutes)} min</div>
      <div class="muted">${preview.items.map((i) => `${Number(i.quantity)}x ${escapeHtml(i.name)}`).join(", ")}</div>
      <div class="muted">Deliver to: ${escapeHtml(preview.delivery_address)}</div>
      <div>Subtotal: ₹${Number(preview.subtotal)} &bull; Delivery: ${preview.delivery_fee === 0 ? "FREE" : "₹" + Number(preview.delivery_fee)}</div>
      <div><strong>Final Total: ₹${Number(preview.total_amount)}</strong></div>
    `;
    const warnEl = $("confirm-warnings");
    const warns = [];
    if (preview.requires_high_value_confirmation) warns.push(`High-value order (&gt; ₹2,000): explicit re-confirmation required.`);
    if (preview.exceeds_default_budget) warns.push(`Exceeds your default budget of ₹${Number(state.user?.default_budget || 0)}.`);
    if (warns.length) {
      warnEl.className = "warning-banner";
      warnEl.innerHTML = warns.join("<br/>");
    } else {
      warnEl.className = "hidden";
      warnEl.innerHTML = "";
    }
    closeModal("mobile-cart-modal");
    openModal("confirm-modal");
  } catch (err) {
    alert(err.message);
  }
};

if ($("btn-confirm-place-order")) {
  $("btn-confirm-place-order").addEventListener("click", async () => {
    if (!pendingPreviewData) return;
    const btn = $("btn-confirm-place-order");
    btn.disabled = true;
    btn.textContent = "Placing Order...";
    try {
      const order = await api("/api/orders/place", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
          confirmation_id: pendingPreviewData.confirmation_id,
          high_value_confirmed: Boolean(pendingPreviewData.requires_high_value_confirmation),
          budget_override_confirmed: Boolean(pendingPreviewData.exceeds_default_budget),
        }),
      });
      pendingPreviewData = null;
      closeModal("confirm-modal");
      await refreshCart();
      showToast(`Order ${order.order_id} placed!`, "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Confirm & Place Order";
    }
  });
}

$("btn-clear-cart").addEventListener("click", async () => {
  if (!state.token) return;
  const cart = await api("/api/cart", { method: "DELETE" });
  renderCart(cart);
});

// --- Live Order SSE & Stepper ---
function connectOrderStream() {
  if (state.orderSource) state.orderSource.close();
  if (!state.token) return;
  const es = new EventSource(`/api/orders/stream?token=${encodeURIComponent(state.token)}`);
  es.onmessage = (ev) => {
    const data = JSON.parse(ev.data);
    state.latestOrders = data.orders || [];
    renderOrders(state.latestOrders);
    renderFullOrders(state.latestOrders);
  };
  state.orderSource = es;
}

window.addEventListener("beforeunload", () => {
  if (state.orderSource) state.orderSource.close();
});

function renderOrders(orders) {
  const body = $("orders-body");
  if (!orders.length) {
    body.innerHTML = `<p class="muted">No orders placed yet.</p>`;
    return;
  }
  body.innerHTML = orders.map((o) => {
    const canCancel = !["OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"].includes(o.status);
    const safeOrderId = escapeHtml(o.order_id);
    const safeStatus = escapeHtml(o.status);
    const itemsSummary = o.items.map((i) => `${Number(i.quantity)}x ${escapeHtml(i.name)}`).join(", ");
    return `
      <div class="order-card">
        <div class="order-top">
          <strong>${safeOrderId}</strong>
          <span class="status-badge ${safeStatus}">${safeStatus}</span>
        </div>
        <div>${escapeHtml(o.restaurant_name)} &bull; ₹${Number(o.total_amount)} &bull; ETA ${Number(o.eta_minutes)}m</div>
        <div class="muted">${itemsSummary}</div>
        ${canCancel ? `<button class="btn btn-sm btn-ghost" style="margin-top:8px;" onclick="cancelOrder('${safeOrderId}')">Cancel Order</button>` : ""}
      </div>`;
  }).join("");
}

const ORDER_STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

function renderFullOrders(orders) {
  const container = $("full-orders-list");
  if (!container) return;
  if (!state.token) {
    container.innerHTML = `<div class="card glass empty-card"><p class="muted">Sign in to view your orders.</p></div>`;
    return;
  }
  if (!orders.length) {
    container.innerHTML = `<div class="card glass empty-card"><p class="muted">No orders placed yet. Ask Genie or browse Restaurants to place your first order!</p></div>`;
    return;
  }
  container.innerHTML = orders.map((o) => {
    const canCancel = !["OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"].includes(o.status);
    const curIdx = ORDER_STEPS.indexOf(o.status);
    const stepperHtml = o.status === "CANCELLED"
      ? `<div class="warning-banner" style="border-color:var(--red);color:var(--red);">Order Cancelled</div>`
      : `<div class="stepper">${ORDER_STEPS.map((st, idx) => {
          const cls = idx < curIdx ? "done" : idx === curIdx ? "current" : "";
          return `<div class="step-node ${cls}">${st.replace(/_/g, " ")}</div>`;
        }).join("")}</div>`;

    return `
      <div class="card glass panel-pad">
        <div class="order-top">
          <strong>${escapeHtml(o.order_id)}</strong>
          <span class="status-badge ${escapeHtml(o.status)}">${escapeHtml(o.status)}</span>
        </div>
        <div><strong>${escapeHtml(o.restaurant_name)}</strong> &bull; ₹${Number(o.total_amount)} &bull; ETA ${Number(o.eta_minutes)}m</div>
        <div class="muted" style="margin-top:4px;">To: ${escapeHtml(o.delivery_address)}</div>
        <div class="muted" style="margin-top:4px;">Items: ${o.items.map((i) => `${Number(i.quantity)}x ${escapeHtml(i.name)}`).join(", ")}</div>
        ${stepperHtml}
        ${canCancel ? `<button class="btn btn-sm btn-ghost" onclick="cancelOrder('${escapeHtml(o.order_id)}')">Cancel Order</button>` : ""}
      </div>
    `;
  }).join("");
}

window.cancelOrder = async (orderId) => {
  try {
    await api(`/api/orders/${orderId}/cancel`, { method: "POST" });
  } catch (err) {
    alert(err.message);
  }
};

// --- Chat & SSE Streaming ---
async function refreshChatHistory() {
  const data = await api("/api/chat/history");
  const container = $("chat-messages");
  if (!data.messages.length) return;
  container.innerHTML = "";
  for (const m of data.messages) {
    appendMessage(m.role === "user" ? "user" : "model", m.content, m.tool_calls || []);
  }
}

function formatChatText(text) {
  let safe = escapeHtml(text);
  safe = safe.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  safe = safe.replace(/`([^`]+)`/g, "<code>$1</code>");
  return safe;
}

function appendMessage(role, text, toolCalls = []) {
  const container = $("chat-messages");
  const empty = container.querySelector(".empty-state");
  if (empty) empty.remove();

  const el = document.createElement("div");
  el.className = `msg ${role}`;

  if (role === "model" && toolCalls.length) {
    const group = createToolGroup(toolCalls.length);
    const list = group.querySelector(".tool-group-list");
    for (const tc of toolCalls) {
      list.appendChild(createToolPill(tc.name, tc.args, tc.result));
    }
    el.appendChild(group);
  }

  const textNode = document.createElement("div");
  textNode.className = "msg-text";
  textNode.innerHTML = role === "model" ? formatChatText(text) : escapeHtml(text);
  el.appendChild(textNode);

  container.appendChild(el);
  container.scrollTop = container.scrollHeight;
  return { el, textNode };
}

function createToolGroup(count = 0) {
  const group = document.createElement("details");
  group.className = "tool-group";
  const summary = document.createElement("summary");
  summary.className = "tool-group-summary";
  summary.textContent = count ? `⚡ ${count} tool call${count > 1 ? "s" : ""} (click to inspect)` : "⚡ Running tools...";
  group.appendChild(summary);
  const list = document.createElement("div");
  list.className = "tool-group-list";
  group.appendChild(list);
  return group;
}

function createToolPill(name, args, result = null) {
  const details = document.createElement("details");
  details.className = "tool-pill";
  const summary = document.createElement("summary");
  const isErr = result && (result.error || result.guardrail_blocked);
  const statusCls = result === null ? "running" : isErr ? "failed" : "done";
  const statusTxt = result === null ? "Running" : isErr ? "Blocked" : "Completed";
  summary.innerHTML = `${escapeHtml(name)}(${escapeHtml(JSON.stringify(args))}) <span class="tool-status ${statusCls}">${statusTxt}</span>`;
  details.appendChild(summary);
  if (result !== null) {
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(result, null, 2);
    details.appendChild(pre);
  }
  return details;
}

async function sendChatMessage(message) {
  if (!state.token) {
    openModal("auth-modal");
    return;
  }
  const cleanMsg = (message || "").trim();
  if (!cleanMsg || state.isSending) return;
  state.isSending = true;
  $("btn-send").disabled = true;

  try {
    appendMessage("user", cleanMsg);
    const { el, textNode } = appendMessage("model", "");
    let toolGroup = null;
    let toolCount = 0;
    let rawReply = "";

    const typingEl = document.createElement("div");
    typingEl.className = "typing-indicator";
    typingEl.textContent = "Genie is thinking...";
    el.insertBefore(typingEl, textNode);

    const res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ message: cleanMsg }),
    });
    if (!res.ok || !res.body) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Server error (${res.status})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let currentPills = [];

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines.pop() || "";
      for (const chunk of lines) {
        if (!chunk.startsWith("data: ")) continue;
        const ev = JSON.parse(chunk.slice(6));
        if (ev.type === "reasoning") {
          typingEl.textContent = "Genie is checking restaurants & guardrails...";
        } else if (ev.type === "tool_call") {
          typingEl.textContent = `Running ${ev.name}...`;
          if (!toolGroup) {
            toolGroup = createToolGroup(0);
            el.insertBefore(toolGroup, typingEl);
          }
          toolCount += 1;
          toolGroup.querySelector(".tool-group-summary").textContent =
            `⚡ ${toolCount} tool call${toolCount > 1 ? "s" : ""} (click to inspect)`;
          const pill = createToolPill(ev.name, ev.args);
          toolGroup.querySelector(".tool-group-list").appendChild(pill);
          currentPills.push(pill);
        } else if (ev.type === "tool_result") {
          const last = currentPills[currentPills.length - 1];
          if (last) {
            const badge = last.querySelector(".tool-status");
            const isErr = ev.result && (ev.result.error || ev.result.guardrail_blocked);
            if (badge) {
              badge.className = `tool-status ${isErr ? "failed" : "done"}`;
              badge.textContent = isErr ? "Blocked" : "Completed";
            }
            const pre = document.createElement("pre");
            pre.textContent = JSON.stringify(ev.result, null, 2);
            last.appendChild(pre);
          }
        } else if (ev.type === "cart") {
          renderCart(ev.cart);
        } else if (ev.type === "token") {
          typingEl.remove();
          rawReply += ev.text;
          textNode.innerHTML = formatChatText(rawReply);
        } else if (ev.type === "done") {
          typingEl.remove();
          if ($("tts-toggle").checked && "speechSynthesis" in window) {
            window.speechSynthesis.cancel();
            window.speechSynthesis.speak(new SpeechSynthesisUtterance(ev.reply));
          }
        } else if (ev.type === "error") {
          typingEl.remove();
          textNode.textContent = `Error: ${ev.detail}`;
        }
        $("chat-messages").scrollTop = $("chat-messages").scrollHeight;
      }
    }
  } catch (err) {
    typingEl.remove();
    textNode.textContent = `Error: ${err.message}`;
  } finally {
    state.isSending = false;
    $("btn-send").disabled = false;
  }
}

$("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("chat-input").value.trim();
  if (!msg) return;
  $("chat-input").value = "";
  await sendChatMessage(msg);
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => sendChatMessage(chip.dataset.prompt));
});

$("btn-clear-chat").addEventListener("click", async () => {
  if (!state.token) return;
  await api("/api/chat/history", { method: "DELETE" });
  $("chat-messages").innerHTML = `<div class="empty-state"><div class="hero-3d-badge" aria-hidden="true">🍲</div><h3>Chat cleared</h3><p>Ask Genie anything to start a new order.</p></div>`;
});

// --- Bonus: Voice Ordering (Web Speech API) ---
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRecognition) {
  const rec = new SpeechRecognition();
  rec.lang = "en-IN";
  rec.interimResults = false;
  rec.continuous = false;
  rec.maxAlternatives = 1;

  let isRecording = false;
  let finalTranscript = "";

  $("btn-mic").addEventListener("click", () => {
    if (isRecording) {
      rec.stop();
      return;
    }
    if (state.isSending) return;
    finalTranscript = "";
    isRecording = true;
    $("btn-mic").classList.add("recording");
    rec.start();
  });

  rec.onresult = (event) => {
    let combined = "";
    for (let i = 0; i < event.results.length; i++) {
      combined += event.results[i][0].transcript + " ";
    }
    finalTranscript = combined.trim();
    $("chat-input").value = finalTranscript;
  };

  rec.onerror = () => {
    isRecording = false;
    finalTranscript = "";
    $("btn-mic").classList.remove("recording");
  };

  rec.onend = () => {
    isRecording = false;
    $("btn-mic").classList.remove("recording");
    const toSend = finalTranscript.trim();
    finalTranscript = "";
    if (toSend) {
      $("chat-input").value = "";
      sendChatMessage(toSend);
    }
  };
} else {
  $("btn-mic").title = "Speech recognition not supported in this browser";
  $("btn-mic").disabled = true;
}

// --- Group Ordering ---
$("btn-create-group").addEventListener("click", async () => {
  if (!state.token) {
    openModal("auth-modal");
    return;
  }
  try {
    const grp = await api("/api/group-orders", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({}),
    });
    state.activeGroupId = grp.group_id;
    $("group-id-display").textContent = state.activeGroupId;
    if ($("group-link-display")) {
      $("group-link-display").textContent = `${window.location.origin}/?group=${state.activeGroupId}`;
    }
    $("group-active-box").classList.remove("hidden");
    renderGroupItems(grp);
  } catch (err) {
    alert(err.message);
  }
});

if ($("btn-copy-group-link")) {
  $("btn-copy-group-link").addEventListener("click", async () => {
    if (!state.activeGroupId) return;
    await navigator.clipboard.writeText(`${window.location.origin}/?group=${state.activeGroupId}`);
    $("btn-copy-group-link").textContent = "Link Copied!";
    setTimeout(() => ($("btn-copy-group-link").textContent = "Copy Invite Link"), 1500);
  });
}

$("group-join-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const gid = $("grp-join-id").value.trim();
  if (!gid) return;
  try {
    const grp = await api(`/api/group-orders/${encodeURIComponent(gid)}`);
    state.activeGroupId = grp.group_id;
    $("group-id-display").textContent = state.activeGroupId;
    if ($("group-link-display")) {
      $("group-link-display").textContent = `${window.location.origin}/?group=${state.activeGroupId}`;
    }
    $("group-active-box").classList.remove("hidden");
    renderGroupItems(grp);
  } catch (err) {
    alert(err.message);
  }
});

function renderGroupItems(grp) {
  if (!grp.items || !grp.items.length) {
    $("group-items-list").textContent = "No items yet.";
    return;
  }
  $("group-items-list").innerHTML = grp.items
    .map((i) => `<div class="order-card">${escapeHtml(i.participant_name)}: ${Number(i.quantity)}x ${escapeHtml(i.name)} (₹${Number(i.line_total)})</div>`)
    .join("");
}

$("group-add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.activeGroupId) return;
  try {
    const grp = await api(`/api/group-orders/${encodeURIComponent(state.activeGroupId)}/items`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        participant_name: $("grp-name").value,
        dish_id: $("grp-dish").value,
        quantity: Number($("grp-qty").value || 1),
      }),
    });
    renderGroupItems(grp);
  } catch (err) {
    alert(err.message);
  }
});

$("btn-import-group").addEventListener("click", async () => {
  if (!state.token) {
    openModal("auth-modal");
    return;
  }
  if (!state.activeGroupId) return;
  try {
    const cart = await api(`/api/group-orders/${encodeURIComponent(state.activeGroupId)}/import`, {
      method: "POST",
    });
    renderCart(cart);
    navigateTo("chat");
  } catch (err) {
    alert(err.message);
  }
});

// --- 3D Interactive Background Canvas & Pointer Tilt Physics ---

function init3DBackground() {
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const canvas = $("bg-3d-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  let w = (canvas.width = window.innerWidth);
  let h = (canvas.height = window.innerHeight);
  window.addEventListener("resize", () => {
    w = canvas.width = window.innerWidth;
    h = canvas.height = window.innerHeight;
  });

  const colors = ["#ff6b35", "#ec4899", "#8b5cf6", "#06b6d4", "#10b981"];
  const nodes = Array.from({ length: 55 }, (_, i) => ({
    x: (Math.random() - 0.5) * 1400,
    y: (Math.random() - 0.5) * 900,
    z: Math.random() * 900 + 100,
    vx: (Math.random() - 0.5) * 0.45,
    vy: (Math.random() - 0.5) * 0.45,
    vz: (Math.random() - 0.5) * 0.9,
    color: colors[i % colors.length],
  }));

  function frame() {
    ctx.clearRect(0, 0, w, h);
    const fov = 520;
    const projected = [];
    for (const n of nodes) {
      n.x += n.vx;
      n.y += n.vy;
      n.z += n.vz;
      if (n.z < 80 || n.z > 1000) n.vz *= -1;
      if (Math.abs(n.x) > 800) n.vx *= -1;
      if (Math.abs(n.y) > 550) n.vy *= -1;

      const scale = fov / n.z;
      const sx = w / 2 + n.x * scale;
      const sy = h / 2 + n.y * scale;
      projected.push({ sx, sy, scale, color: n.color });

      ctx.beginPath();
      ctx.arc(sx, sy, Math.max(1.2, 3.2 * scale), 0, Math.PI * 2);
      ctx.fillStyle = n.color;
      ctx.globalAlpha = Math.min(0.85, scale * 0.8);
      ctx.fill();
    }

    for (let i = 0; i < projected.length; i++) {
      for (let j = i + 1; j < projected.length; j++) {
        const dx = projected[i].sx - projected[j].sx;
        const dy = projected[i].sy - projected[j].sy;
        const dist = Math.hypot(dx, dy);
        if (dist < 130) {
          ctx.beginPath();
          ctx.moveTo(projected[i].sx, projected[i].sy);
          ctx.lineTo(projected[j].sx, projected[j].sy);
          ctx.strokeStyle = projected[i].color;
          ctx.globalAlpha = (1 - dist / 130) * 0.16;
          ctx.lineWidth = 1;
          ctx.stroke();
        }
      }
    }
    ctx.globalAlpha = 1;
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

function bindTiltCards() {
  document.querySelectorAll("[data-tilt]").forEach((card) => {
    if (card.dataset.tiltBound) return;
    card.dataset.tiltBound = "1";
    card.addEventListener("mousemove", (e) => {
      const rect = card.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      const rx = ((y / rect.height) - 0.5) * -10;
      const ry = ((x / rect.width) - 0.5) * 10;
      card.style.setProperty("--mx", `${(x / rect.width) * 100}%`);
      card.style.setProperty("--my", `${(y / rect.height) * 100}%`);
      card.style.transform = `perspective(900px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateY(-4px)`;
    });
    card.addEventListener("mouseleave", () => {
      card.style.transform = "";
    });
  });
}

init3DBackground();
bindTiltCards();
bootstrapUser();

const urlGroup = new URLSearchParams(window.location.search).get("group");
if (urlGroup) {
  navigateTo("group");
  $("grp-join-id").value = urlGroup;
  $("group-join-form").dispatchEvent(new Event("submit"));
}
