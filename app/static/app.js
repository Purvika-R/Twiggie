const state = {
  token: localStorage.getItem("twiggy_token") || "",
  user: null,
  history: [],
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

function renderCart(cart) {
  const list = $("cart-items");
  const summary = $("cart-summary");
  const previewBtn = $("preview-btn");
  if (!cart || !cart.items || cart.items.length === 0) {
    list.innerHTML = `<p class="muted">Cart is empty.</p>`;
    summary.classList.add("hidden");
    previewBtn.classList.add("hidden");
    return;
  }
  list.innerHTML = cart.items
    .map(
      (i) => `
      <div class="cart-item">
        <span>${i.quantity}× ${i.dish_name}</span>
        <strong>₹${i.line_total}</strong>
      </div>`
    )
    .join("");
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
  $("auth-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");

  const [cartRes, ordersRes] = await Promise.all([
    fetch("/api/cart", { headers: authHeaders() }),
    fetch("/api/orders", { headers: authHeaders() }),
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
  $("chat-text").value = "Preview my order";
  $("chat-form").dispatchEvent(new Event("submit"));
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
        appendMessage("tool", `→ Tool: ${evt.name}(${JSON.stringify(evt.arguments)})`);
      } else if (evt.type === "tool_result") {
        const status = evt.result?.ok === false ? `BLOCKED: ${evt.result.error}` : "OK";
        appendMessage("tool", `← ${evt.name}: ${status}`);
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
