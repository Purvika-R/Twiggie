const state = {
  token: localStorage.getItem("twiggy_token") || "",
  user: null,
  history: [],
  nameCache: TwiggyTrace.createNameCache(),
};

const $ = (id) => document.getElementById(id);

function authHeaders() {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${state.token}`,
  };
}

function showError(msg) {
  const el = $("auth-error");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function appendMessage(kind, text) {
  const div = document.createElement("div");
  div.className = `msg ${kind}`;
  div.textContent = text;
  $("messages").appendChild(div);
  $("messages").scrollTop = $("messages").scrollHeight;
  return div;
}

function createTraceCard(name, args) {
  const card = document.createElement("div");
  card.className = "msg tool trace-card";

  const summaryEl = document.createElement("div");
  summaryEl.className = "trace-summary";
  summaryEl.textContent = TwiggyTrace.formatToolSummary(name, args, null, state.nameCache);

  const statusEl = document.createElement("div");
  statusEl.className = "trace-status trace-pending";
  statusEl.textContent = "Running...";

  const detailsEl = document.createElement("details");
  detailsEl.className = "trace-details";

  const detailsSummary = document.createElement("summary");
  detailsSummary.textContent = "Details";

  const rawEl = document.createElement("pre");
  rawEl.className = "trace-raw";
  rawEl.textContent = TwiggyTrace.formatRawDetails(name, args, null, false);

  detailsEl.appendChild(detailsSummary);
  detailsEl.appendChild(rawEl);
  card.appendChild(summaryEl);
  card.appendChild(statusEl);
  card.appendChild(detailsEl);

  $("messages").appendChild(card);
  $("messages").scrollTop = $("messages").scrollHeight;

  return { name, args, card, summaryEl, statusEl, rawEl };
}

function updateTraceCard(entry, result) {
  TwiggyTrace.recordNamesFromResult(result, state.nameCache);
  entry.summaryEl.textContent = TwiggyTrace.formatToolSummary(
    entry.name,
    entry.args,
    result,
    state.nameCache
  );
  const outcome = TwiggyTrace.formatToolOutcome(result);
  entry.statusEl.textContent = outcome.text;
  entry.statusEl.className = `trace-status trace-${outcome.status}`;
  entry.rawEl.textContent = TwiggyTrace.formatRawDetails(entry.name, entry.args, result, true);
  $("messages").scrollTop = $("messages").scrollHeight;
}

function renderCart(cart) {
  TwiggyTrace.recordNamesFromResult(cart, state.nameCache);
  const list = $("cart-items");
  const summary = $("cart-summary");
  const previewBtn = $("preview-btn");
  if (!cart || !cart.items || cart.items.length === 0) {
    list.innerHTML = `<p class="muted">Cart is empty.</p>`;
    summary.classList.add("hidden");
    previewBtn.classList.add("hidden");
    return;
  }
  list.innerHTML = "";
  for (const i of cart.items) {
    const row = document.createElement("div");
    row.className = "cart-item";

    const info = document.createElement("div");
    info.className = "cart-item-info";

    const title = document.createElement("div");
    title.className = "cart-item-title";
    title.textContent = `${i.quantity}× ${i.dish_name || i.name} `;

    const idBadge = document.createElement("span");
    idBadge.className = "cart-dish-id";
    idBadge.textContent = `(${i.dish_id})`;
    title.appendChild(idBadge);

    const meta = document.createElement("div");
    meta.className = "cart-item-meta";
    meta.textContent = `₹${i.unit_price} each · ${i.prep_minutes} min prep`;

    info.appendChild(title);
    info.appendChild(meta);

    const totalEl = document.createElement("strong");
    totalEl.textContent = `₹${i.line_total}`;

    row.appendChild(info);
    row.appendChild(totalEl);
    list.appendChild(row);
  }
  const hv = cart.requires_high_value_confirm ? " · ⚠ >₹2000 confirm required" : "";
  summary.textContent = `Total: ₹${cart.total_amount} · ETA ~${cart.eta_minutes} min${hv}`;
  summary.classList.remove("hidden");
  previewBtn.classList.remove("hidden");
}

function renderOrders(orders) {
  const el = $("orders-list");
  if (!orders || orders.length === 0) {
    el.innerHTML = `<p class="muted">No orders yet.</p>`;
    return;
  }
  el.innerHTML = orders
    .slice(0, 5)
    .map(
      (o) => `
      <div class="order-card">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <strong>${o.id}</strong>
          <span class="order-status">${o.status}</span>
        </div>
        <div>₹${o.total_amount} · ETA ${o.eta_minutes}m · ${o.restaurant_name || o.restaurant_id}</div>
      </div>`
    )
    .join("");
}

function renderProfile(user) {
  $("user-badge").textContent = `${user.city} · ${user.diet}${
    user.allergens.length ? " · No " + user.allergens.join(", ") : ""
  }`;
  $("user-badge").classList.remove("hidden");
  $("profile-summary").innerHTML = `
    <div><strong>${user.name}</strong> (${user.email})</div>
    <div>Diet: <strong>${user.diet}</strong></div>
    <div>Allergens: <strong>${user.allergens.length ? user.allergens.join(", ") : "None"}</strong></div>
    <div>City: ${user.city}</div>
    <div>Address: ${user.address}</div>
    <div>Budget: ₹${user.default_budget}</div>
  `;
}

function updateHelpBubbleVisibility() {
  const bubble = $("genie-help-bubble");
  if (!bubble) return;
  if (TwiggyBrowse.shouldShowHelpBubble(localStorage)) {
    bubble.classList.remove("hidden");
  } else {
    bubble.classList.add("hidden");
  }
}

function openChat() {
  $("chat-widget").classList.remove("hidden");
  TwiggyBrowse.markChatOpened(localStorage);
  updateHelpBubbleVisibility();
  $("chat-text").focus();
}

function closeChat() {
  $("chat-widget").classList.add("hidden");
}

function renderBrowseGrid(restaurantsWithMenus, city) {
  $("browse-title").textContent = city ? `Open Restaurants in ${city}` : "Open Restaurants";
  const grid = $("restaurant-grid");
  const statusEl = $("browse-status");
  grid.innerHTML = "";

  if (!restaurantsWithMenus || restaurantsWithMenus.length === 0) {
    statusEl.textContent = "No open restaurants with safe dishes match your filter right now.";
    statusEl.classList.remove("hidden");
    return;
  }
  statusEl.classList.add("hidden");

  for (const entry of restaurantsWithMenus) {
    const rest = entry.restaurant;
    const dishes = entry.dishes;

    const card = document.createElement("article");
    card.className = "restaurant-card";

    const head = document.createElement("div");
    head.className = "rest-head";

    const titleWrap = document.createElement("div");
    const nameEl = document.createElement("h3");
    nameEl.className = "rest-name";
    nameEl.textContent = rest.name;
    const cuisineEl = document.createElement("div");
    cuisineEl.className = "rest-cuisine";
    cuisineEl.textContent = rest.cuisine;
    titleWrap.appendChild(nameEl);
    titleWrap.appendChild(cuisineEl);

    const statusPill = document.createElement("span");
    statusPill.className = `status-pill ${rest.is_open ? "open" : "closed"}`;
    statusPill.textContent = rest.is_open ? "Open" : "Closed";

    head.appendChild(titleWrap);
    head.appendChild(statusPill);

    const meta = document.createElement("div");
    meta.className = "rest-meta";
    const etaText = rest.estimated_eta_minutes ? `${rest.estimated_eta_minutes} min` : "—";
    meta.textContent = `★ ${rest.rating} · ${TwiggyBrowse.formatPriceBand(rest.price_band)} · ${etaText}`;

    const dishList = document.createElement("div");
    dishList.className = "dish-list";

    for (const dish of dishes) {
      const row = document.createElement("div");
      row.className = "dish-row";

      const img = document.createElement("img");
      img.className = "dish-thumb";
      img.loading = "lazy";
      img.src = TwiggyBrowse.getDishImagePath(dish.name);
      img.alt = dish.name;

      const info = document.createElement("div");
      info.className = "dish-info";

      const dName = document.createElement("div");
      dName.className = "dish-name";
      dName.textContent = `${dish.name} `;

      const dId = document.createElement("span");
      dId.className = "dish-id-inline";
      dId.textContent = `(${dish.id})`;
      dName.appendChild(dId);

      const dMeta = document.createElement("div");
      dMeta.className = "dish-meta";
      dMeta.textContent = `₹${dish.price} · ${dish.prep_minutes} min`;

      info.appendChild(dName);
      info.appendChild(dMeta);

      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "btn-add";
      addBtn.textContent = "Add";
      addBtn.onclick = async () => {
        addBtn.disabled = true;
        addBtn.textContent = "Adding...";
        const res = await fetch("/api/cart/items", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ dish_id: dish.id, quantity: 1 }),
        });
        const data = await res.json();
        if (res.ok) {
          renderCart(data);
          addBtn.textContent = "Added";
          setTimeout(() => {
            addBtn.textContent = "Add";
            addBtn.disabled = false;
          }, 900);
        } else {
          const msg = data?.detail?.message || data?.detail || "Could not add item";
          addBtn.textContent = "Add";
          addBtn.disabled = false;
          alert(msg);
        }
      };

      row.appendChild(img);
      row.appendChild(info);
      row.appendChild(addBtn);
      dishList.appendChild(row);
    }

    card.appendChild(head);
    card.appendChild(meta);
    card.appendChild(dishList);
    grid.appendChild(card);
  }
}

async function loadBrowse(query = "") {
  const statusEl = $("browse-status");
  statusEl.textContent = "Loading open restaurants...";
  statusEl.classList.remove("hidden");

  const city = state.user?.city || "";
  const params = new URLSearchParams({
    city,
    include_closed: "false",
    respect_user_safety: "true",
    limit: "50",
  });
  if (query) params.set("q", query);

  const res = await fetch(`/api/restaurants?${params.toString()}`, { headers: authHeaders() });
  if (!res.ok) {
    statusEl.textContent = "Could not load restaurants right now.";
    return;
  }
  const data = await res.json();
  const openRestaurants = (data.restaurants || []).filter((r) => r.is_open);

  const menus = await Promise.all(
    openRestaurants.map(async (rest) => {
      const mRes = await fetch(
        `/api/restaurants/${encodeURIComponent(rest.id)}/menu?include_unsafe=false`,
        { headers: authHeaders() }
      );
      if (!mRes.ok) return null;
      const mData = await mRes.json();
      TwiggyTrace.recordNamesFromResult(mData, state.nameCache);
      const safeDishes = TwiggyBrowse.filterSafeDishes(mData.dishes || []);
      if (safeDishes.length === 0) return null;
      return { restaurant: mData.restaurant || rest, dishes: safeDishes };
    })
  );

  renderBrowseGrid(menus.filter(Boolean), data.city || city);
}

async function loadWorkspace() {
  const me = await fetch("/api/profile", { headers: authHeaders() });
  if (!me.ok) {
    localStorage.removeItem("twiggy_token");
    state.token = "";
    $("auth-view").classList.remove("hidden");
    $("app-view").classList.add("hidden");
    return;
  }
  state.user = await me.json();
  renderProfile(state.user);
  updateHelpBubbleVisibility();
  $("auth-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");

  const [cartRes, ordersRes] = await Promise.all([
    fetch("/api/cart", { headers: authHeaders() }),
    fetch("/api/orders", { headers: authHeaders() }),
    loadBrowse(),
  ]);
  if (cartRes.ok) renderCart(await cartRes.json());
  if (ordersRes.ok) renderOrders((await ordersRes.json()).orders);
}

$("tab-login").onclick = () => {
  $("tab-login").classList.add("active");
  $("tab-signup").classList.remove("active");
  $("login-form").classList.remove("hidden");
  $("signup-form").classList.add("hidden");
  $("auth-error").classList.add("hidden");
};
$("tab-signup").onclick = () => {
  $("tab-signup").classList.add("active");
  $("tab-login").classList.remove("active");
  $("signup-form").classList.remove("hidden");
  $("login-form").classList.add("hidden");
  $("auth-error").classList.add("hidden");
};

$("login-form").onsubmit = async (e) => {
  e.preventDefault();
  $("auth-error").classList.add("hidden");
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: $("login-email").value,
      password: $("login-password").value,
    }),
  });
  const data = await res.json();
  if (!res.ok) return showError(data.detail || "Login failed");
  state.token = data.token;
  localStorage.setItem("twiggy_token", state.token);
  await loadWorkspace();
};

$("signup-form").onsubmit = async (e) => {
  e.preventDefault();
  $("auth-error").classList.add("hidden");
  const allergens = $("su-allergens").value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  const res = await fetch("/api/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: $("su-name").value,
      email: $("su-email").value,
      password: $("su-password").value,
      city: $("su-city").value,
      diet: $("su-diet").value,
      address: $("su-address").value,
      allergens,
      default_budget: parseInt($("su-budget").value || "500", 10),
    }),
  });
  const data = await res.json();
  if (!res.ok) return showError(data.detail || "Signup failed");
  state.token = data.token;
  localStorage.setItem("twiggy_token", state.token);
  await loadWorkspace();
};

$("logout-btn").onclick = () => {
  localStorage.removeItem("twiggy_token");
  state.token = "";
  state.history = [];
  location.reload();
};

$("clear-cart-btn").onclick = async () => {
  const res = await fetch("/api/cart", { method: "DELETE", headers: authHeaders() });
  if (res.ok) renderCart(await res.json());
};

$("refresh-orders-btn").onclick = async () => {
  const res = await fetch("/api/orders", { headers: authHeaders() });
  if (res.ok) renderOrders((await res.json()).orders);
};

$("preview-btn").onclick = async () => {
  openChat();
  $("chat-text").value = "Preview my order";
  $("chat-form").dispatchEvent(new Event("submit"));
};

$("genie-fab").onclick = () => openChat();
$("genie-help-bubble").onclick = () => openChat();
$("chat-close-btn").onclick = () => closeChat();

$("browse-search-form").onsubmit = async (e) => {
  e.preventDefault();
  await loadBrowse($("browse-search-input").value.trim());
};

$("chat-form").onsubmit = async (e) => {
  e.preventDefault();
  const text = $("chat-text").value.trim();
  if (!text) return;
  $("chat-text").value = "";
  appendMessage("user", text);

  const res = await fetch("/api/chat", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ message: text, history: state.history }),
  });
  if (!res.ok) {
    appendMessage("assistant", `Error: ${res.statusText}`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  const pendingTraces = {};
  let buf = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const parts = buf.split("\n\n");
    buf = parts.pop() || "";

    for (const chunk of parts) {
      if (!chunk.startsWith("data: ")) continue;
      const evt = JSON.parse(chunk.slice(6));
      if (evt.type === "tool_call") {
        const entry = createTraceCard(evt.name, evt.arguments);
        if (!pendingTraces[evt.name]) pendingTraces[evt.name] = [];
        pendingTraces[evt.name].push(entry);
      } else if (evt.type === "tool_result") {
        const queue = pendingTraces[evt.name];
        const entry = queue && queue.length ? queue.shift() : createTraceCard(evt.name, {});
        updateTraceCard(entry, evt.result);
      } else if (evt.type === "assistant_message") {
        appendMessage("assistant", evt.content);
        state.history.push({ role: "user", content: text });
        state.history.push({ role: "assistant", content: evt.content });
      } else if (evt.type === "done") {
        if (evt.cart) renderCart(evt.cart);
        const ordRes = await fetch("/api/orders", { headers: authHeaders() });
        if (ordRes.ok) renderOrders((await ordRes.json()).orders);
      } else if (evt.type === "error") {
        appendMessage("assistant", `⚠ ${evt.error}`);
      }
    }
  }
};

if (state.token) {
  loadWorkspace();
}
