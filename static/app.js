const state = {
  token: localStorage.getItem("twiggy_token") || "",
  user: null,
  orderSource: null,
  pendingConfirmationId: null,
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
}

function openModal(id) { $(id).classList.remove("hidden"); }
function closeModal(id) { $(id).classList.add("hidden"); }

document.querySelectorAll("[data-close]").forEach((btn) => {
  btn.addEventListener("click", () => closeModal(btn.dataset.close));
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
  if (state.orderSource) state.orderSource.close();
  renderAuthUI();
});

$("btn-mcp-info").addEventListener("click", () => {
  $("mcp-url").textContent = `${window.location.origin}/mcp`;
  $("mcp-token-display").textContent = state.token || "(sign in first)";
  openModal("mcp-modal");
});

$("btn-copy-token").addEventListener("click", async () => {
  if (!state.token) return;
  await navigator.clipboard.writeText(state.token);
  $("btn-copy-token").textContent = "Copied!";
  setTimeout(() => ($("btn-copy-token").textContent = "Copy Bearer Token"), 1500);
});

$("btn-profile").addEventListener("click", () => {
  if (!state.user) return;
  $("prof-name").value = state.user.name;
  $("prof-city").value = state.user.city;
  $("prof-diet").value = state.user.diet;
  $("prof-address").value = state.user.address;
  $("prof-allergens").value = (state.user.allergens || []).join(", ");
  $("prof-budget").value = state.user.default_budget;
  openModal("profile-modal");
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
    await // Group Ordering
let activeGroupId = "";

$("btn-group-order").addEventListener("click", () => openModal("group-modal"));

$("btn-create-group").addEventListener("click", async () => {
  try {
    const grp = await api("/api/group-orders", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({}),
    });
    activeGroupId = grp.group_id;
    $("group-id-display").textContent = activeGroupId;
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
    .map((i) => `<div>${escapeHtml(i.participant_name)}: ${Number(i.quantity)}x ${escapeHtml(i.name)} (₹${Number(i.line_total)})</div>`)
    .join("");
}

$("group-add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!activeGroupId) return;
  try {
    const grp = await api(`/api/group-orders/${encodeURIComponent(activeGroupId)}/items`, {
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
  if (!activeGroupId) return;
  try {
    const cart = await api(`/api/group-orders/${encodeURIComponent(activeGroupId)}/import`, {
      method: "POST",
    });
    renderCart(cart);
    closeModal("group-modal");
  } catch (err) {
    alert(err.message);
  }
});

bootstrapUser();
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
    await // Group Ordering
let activeGroupId = "";

$("btn-group-order").addEventListener("click", () => openModal("group-modal"));

$("btn-create-group").addEventListener("click", async () => {
  try {
    const grp = await api("/api/group-orders", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({}),
    });
    activeGroupId = grp.group_id;
    $("group-id-display").textContent = activeGroupId;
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
    .map((i) => `<div>${escapeHtml(i.participant_name)}: ${Number(i.quantity)}x ${escapeHtml(i.name)} (₹${Number(i.line_total)})</div>`)
    .join("");
}

$("group-add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!activeGroupId) return;
  try {
    const grp = await api(`/api/group-orders/${encodeURIComponent(activeGroupId)}/items`, {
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
  if (!activeGroupId) return;
  try {
    const cart = await api(`/api/group-orders/${encodeURIComponent(activeGroupId)}/import`, {
      method: "POST",
    });
    renderCart(cart);
    closeModal("group-modal");
  } catch (err) {
    alert(err.message);
  }
});

bootstrapUser();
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
    await // Group Ordering
let activeGroupId = "";

$("btn-group-order").addEventListener("click", () => openModal("group-modal"));

$("btn-create-group").addEventListener("click", async () => {
  try {
    const grp = await api("/api/group-orders", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({}),
    });
    activeGroupId = grp.group_id;
    $("group-id-display").textContent = activeGroupId;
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
    .map((i) => `<div>${escapeHtml(i.participant_name)}: ${Number(i.quantity)}x ${escapeHtml(i.name)} (₹${Number(i.line_total)})</div>`)
    .join("");
}

$("group-add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!activeGroupId) return;
  try {
    const grp = await api(`/api/group-orders/${encodeURIComponent(activeGroupId)}/items`, {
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
  if (!activeGroupId) return;
  try {
    const cart = await api(`/api/group-orders/${encodeURIComponent(activeGroupId)}/import`, {
      method: "POST",
    });
    renderCart(cart);
    closeModal("group-modal");
  } catch (err) {
    alert(err.message);
  }
});

bootstrapUser();
  } catch (err) {
    $("auth-error").textContent = err.message;
  }
});

$("profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();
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
  closeModal("profile-modal");
});

function renderAuthUI() {
  const loggedIn = Boolean(state.user);
  $("user-badge").classList.toggle("hidden", !loggedIn);
  $("btn-profile").classList.toggle("hidden", !loggedIn);
  $("btn-group-order").classList.toggle("hidden", !loggedIn);
  $("btn-logout").classList.toggle("hidden", !loggedIn);
  $("btn-auth").classList.toggle("hidden", loggedIn);
  if (loggedIn) {
    $("badge-name").textContent = state.user.name;
    const allerg = state.user.allergens?.length ? ` • No ${state.user.allergens.join(", ")}` : "";
    $("badge-meta").textContent = `${state.user.city} • ${state.user.diet.toUpperCase()}${allerg}`;
  }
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
    await Promise.all([refreshCart(), refreshChatHistory()]);
    connectOrderStream();
  } catch {
    setToken("");
    state.user = null;
    renderAuthUI();
  }
}

// Cart rendering & actions
async function refreshCart() {
  if (!state.token) return;
  const cart = await api("/api/cart");
  renderCart(cart);
}

function renderCart(cart) {
  const body = $("cart-body");
  $("btn-clear-cart").classList.toggle("hidden", !cart.items || cart.items.length === 0);
  if (!cart.items || cart.items.length === 0) {
    body.innerHTML = `<p class="muted">Your cart is empty.</p>`;
    state.pendingConfirmationId = null;
    return;
  }

  let html = `<div class="muted" style="margin-bottom:8px;">From <strong>${escapeHtml(cart.restaurant_name)}</strong> &bull; ETA ${Number(cart.eta_minutes)} min</div>`;
  for (const item of cart.items) {
    const safeDishId = escapeHtml(item.dish_id);
    html += `
      <div class="cart-item">
        <div>
          <div><strong>${escapeHtml(item.name)}</strong></div>
          <div class="muted">₹${Number(item.unit_price)} &times; ${Number(item.quantity)} = ₹${Number(item.line_total)}</div>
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

  html += `
    <div class="cart-summary">
      <div style="display:flex;justify-content:space-between;">
        <span>Total</span><strong>₹${cart.total_amount}</strong>
      </div>
      <button class="btn btn-primary full-width" onclick="checkoutFromCart()">Preview &amp; Place Order</button>
    </div>`;
  body.innerHTML = html;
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

window.checkoutFromCart = async () => {
  try {
    const preview = await api("/api/orders/preview", { method: "POST" });
    let hv = false;
    if (preview.requires_high_value_confirmation) {
      const ok = confirm(`Order total is ₹${preview.total_amount} (above ₹2,000). Confirm placing this order?`);
      if (!ok) return;
      hv = true;
    } else {
      const ok = confirm(`Place order from ${preview.restaurant_name} for ₹${preview.total_amount} (ETA ${preview.eta_minutes} min)?`);
      if (!ok) return;
    }
    await api("/api/orders/place", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ confirmation_id: preview.confirmation_id, high_value_confirmed: hv }),
    });
    await refreshCart();
  } catch (err) {
    alert(err.message);
  }
};

$("btn-clear-cart").addEventListener("click", async () => {
  const cart = await api("/api/cart", { method: "DELETE" });
  renderCart(cart);
});

// Live Order SSE
function connectOrderStream() {
  if (state.orderSource) state.orderSource.close();
  if (!state.token) return;
  const es = new EventSource(`/api/orders/stream?token=${encodeURIComponent(state.token)}`);
  es.onmessage = (ev) => {
    const data = JSON.parse(ev.data);
    renderOrders(data.orders || []);
  };
  state.orderSource = es;
}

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

window.cancelOrder = async (orderId) => {
  try {
    await api(`/api/orders/${orderId}/cancel`, { method: "POST" });
  } catch (err) {
    alert(err.message);
  }
};

// Chat & SSE Streaming
async function refreshChatHistory() {
  const data = await api("/api/chat/history");
  const container = $("chat-messages");
  if (!data.messages.length) return;
  container.innerHTML = "";
  for (const m of data.messages) {
    appendMessage(m.role === "user" ? "user" : "model", m.content, m.tool_calls || []);
  }
}

function appendMessage(role, text, toolCalls = []) {
  const container = $("chat-messages");
  const empty = container.querySelector(".empty-state");
  if (empty) empty.remove();

  const el = document.createElement("div");
  el.className = `msg ${role}`;

  if (role === "model" && toolCalls.length) {
    const trace = document.createElement("div");
    trace.className = "tool-trace";
    for (const tc of toolCalls) {
      trace.appendChild(createToolPill(tc.name, tc.args, tc.result));
    }
    el.appendChild(trace);
  }

  const textNode = document.createElement("div");
  textNode.className = "msg-text";
  textNode.textContent = text;
  el.appendChild(textNode);

  container.appendChild(el);
  container.scrollTop = container.scrollHeight;
  return { el, textNode };
}

function createToolPill(name, args, result = null) {
  const details = document.createElement("details");
  details.className = "tool-pill";
  const summary = document.createElement("summary");
  summary.textContent = `tool: ${name}(${JSON.stringify(args)})`;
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
  appendMessage("user", message);
  const { el, textNode } = appendMessage("model", "");
  const traceDiv = document.createElement("div");
  traceDiv.className = "tool-trace";
  el.insertBefore(traceDiv, textNode);

  const typingEl = document.createElement("div");
  typingEl.className = "typing-indicator";
  typingEl.textContent = "Genie is thinking...";
  el.insertBefore(typingEl, textNode);

  const res = await fetch("/api/chat/stream", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ message }),
  });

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
        typingEl.remove();
        const rDiv = document.createElement("div");
        rDiv.className = "reasoning-summary";
        rDiv.textContent = ev.summary;
        traceDiv.appendChild(rDiv);
      } else if (ev.type === "tool_call") {
        typingEl.remove();
        const pill = createToolPill(ev.name, ev.args);
        traceDiv.appendChild(pill);
        currentPills.push(pill);
      } else if (ev.type === "tool_result") {
        const last = currentPills[currentPills.length - 1];
        if (last) {
          const pre = document.createElement("pre");
          pre.textContent = JSON.stringify(ev.result, null, 2);
          last.appendChild(pre);
        }
      } else if (ev.type === "cart") {
        renderCart(ev.cart);
      } else if (ev.type === "token") {
        typingEl.remove();
        textNode.textContent += ev.text;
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
  $("chat-messages").innerHTML = `<div class="empty-state"><h3>Chat cleared</h3><p>Ask Genie anything to start a new order.</p></div>`;
});

// Bonus: Voice Ordering (Web Speech API)
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRecognition) {
  const rec = new SpeechRecognition();
  rec.lang = "en-IN";
  rec.interimResults = false;
  $("btn-mic").addEventListener("click", () => {
    $("btn-mic").classList.add("recording");
    rec.start();
  });
  rec.onresult = (event) => {
    $("btn-mic").classList.remove("recording");
    const transcript = event.results[0][0].transcript;
    $("chat-input").value = transcript;
    sendChatMessage(transcript);
  };
  rec.onerror = () => $("btn-mic").classList.remove("recording");
  rec.onend = () => $("btn-mic").classList.remove("recording");
} else {
  $("btn-mic").title = "Speech recognition not supported in this browser";
  $("btn-mic").disabled = true;
}

// Group Ordering
let activeGroupId = "";

$("btn-group-order").addEventListener("click", () => openModal("group-modal"));

$("btn-create-group").addEventListener("click", async () => {
  try {
    const grp = await api("/api/group-orders", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({}),
    });
    activeGroupId = grp.group_id;
    $("group-id-display").textContent = activeGroupId;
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
    .map((i) => `<div>${escapeHtml(i.participant_name)}: ${Number(i.quantity)}x ${escapeHtml(i.name)} (₹${Number(i.line_total)})</div>`)
    .join("");
}

$("group-add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!activeGroupId) return;
  try {
    const grp = await api(`/api/group-orders/${encodeURIComponent(activeGroupId)}/items`, {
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
  if (!activeGroupId) return;
  try {
    const cart = await api(`/api/group-orders/${encodeURIComponent(activeGroupId)}/import`, {
      method: "POST",
    });
    renderCart(cart);
    closeModal("group-modal");
  } catch (err) {
    alert(err.message);
  }
});

bootstrapUser();
