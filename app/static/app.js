const state = {
  token: localStorage.getItem("twiggy_token") || "",
  user: null,
  history: [],
  orders: [],
  activeCategory: "",
  activeTab: "home",
  voiceOutputEnabled: false,
  isListening: false,
  recognition: null,
  nameCache: TwiggyTrace.createNameCache(),
};

const $ = (id) => document.getElementById(id);

const SPEAKER_OFF_SVG =
  '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">' +
  '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/>' +
  '<line x1="23" y1="9" x2="17" y2="15"/>' +
  '<line x1="17" y1="9" x2="23" y2="15"/></svg>';

const SPEAKER_ON_SVG =
  '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">' +
  '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/>' +
  '<path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>' +
  '<path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>';

const STAR_SVG =
  '<svg viewBox="0 0 24 24" width="12" height="12" fill="currentColor" aria-hidden="true">' +
  '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>';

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

async function addDishToCart(dishId, quantity = 1) {
  const res = await fetch("/api/cart/items", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ dish_id: dishId, quantity }),
  });
  const data = await res.json();
  return { ok: res.ok, data };
}

async function reorderPastOrder(order, btn) {
  const items = TwiggyBrowse.buildReorderItems(order);
  if (items.length === 0) return;

  const originalText = btn ? btn.textContent : "Reorder";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Adding...";
  }

  let lastCart = null;
  let errorMsg = "";
  for (const item of items) {
    const { ok, data } = await addDishToCart(item.dish_id, item.quantity);
    if (ok) {
      lastCart = data;
    } else {
      errorMsg = data?.detail?.message || data?.detail || `Could not add ${item.dish_name}`;
      break;
    }
  }

  if (lastCart) {
    renderCart(lastCart);
  }
  if (errorMsg) {
    if (btn) {
      btn.textContent = originalText;
      btn.disabled = false;
    }
    alert(errorMsg);
    return;
  }

  if (btn) {
    btn.textContent = "Added";
    setTimeout(() => {
      btn.textContent = originalText;
      btn.disabled = false;
    }, 1000);
  }
}

function updateCartBar(cart) {
  const bar = $("cart-bar");
  const text = $("cart-bar-text");
  if (!bar || !text) return;

  const hasItems = cart && Array.isArray(cart.items) && cart.items.length > 0;
  if (!hasItems || state.activeTab !== "home") {
    bar.classList.add("hidden");
    return;
  }
  const totalQty = cart.items.reduce((sum, item) => sum + (Number(item.quantity) || 1), 0);
  const label = totalQty === 1 ? "1 item" : `${totalQty} items`;
  text.textContent = `${label} · ₹${cart.total_amount}`;
  bar.classList.remove("hidden");
}

function renderCart(cart) {
  TwiggyTrace.recordNamesFromResult(cart, state.nameCache);
  state.lastCart = cart;
  const list = $("cart-items");
  const summary = $("cart-summary");
  const previewBtn = $("preview-btn");
  if (!cart || !cart.items || cart.items.length === 0) {
    list.innerHTML = `<p class="muted">Cart is empty.</p>`;
    summary.classList.add("hidden");
    previewBtn.classList.add("hidden");
    updateCartBar(cart);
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
  const hv = cart.requires_high_value_confirm ? " · High-value confirm required (>₹2000)" : "";
  summary.textContent = `Total: ₹${cart.total_amount} · ETA ~${cart.eta_minutes} min${hv}`;
  summary.classList.remove("hidden");
  previewBtn.classList.remove("hidden");
  updateCartBar(cart);
}

function renderOrderAgain(orders) {
  const row = $("order-again-row");
  if (!row) return;
  row.innerHTML = "";

  if (!orders || orders.length === 0) {
    const empty = document.createElement("div");
    empty.className = "empty-inline";
    empty.textContent = "Your past orders will appear here for quick one-tap reordering.";
    row.appendChild(empty);
    return;
  }

  for (const order of orders.slice(0, 6)) {
    const items = TwiggyBrowse.buildReorderItems(order);
    const firstDishName = items[0]?.dish_name || order.restaurant_name || "";

    const card = document.createElement("article");
    card.className = "order-again-card";

    const top = document.createElement("div");
    top.className = "order-again-top";

    const img = document.createElement("img");
    img.className = "order-again-thumb";
    img.loading = "lazy";
    img.src = TwiggyBrowse.getDishImagePath(firstDishName);
    img.alt = firstDishName || "Past order";

    const info = document.createElement("div");
    info.className = "order-again-info";

    const restName = document.createElement("div");
    restName.className = "order-again-rest";
    restName.textContent = order.restaurant_name || order.restaurant_id;

    const itemSummary = document.createElement("div");
    itemSummary.className = "order-again-items";
    itemSummary.textContent = items
      .map((i) => `${i.quantity}× ${i.dish_name}`)
      .join(", ");

    info.appendChild(restName);
    info.appendChild(itemSummary);
    top.appendChild(img);
    top.appendChild(info);

    const foot = document.createElement("div");
    foot.className = "order-again-foot";

    const price = document.createElement("span");
    price.className = "order-again-price";
    price.textContent = `₹${order.total_amount}`;

    const reorderBtn = document.createElement("button");
    reorderBtn.type = "button";
    reorderBtn.className = "btn-reorder";
    reorderBtn.textContent = "Reorder";
    reorderBtn.onclick = () => reorderPastOrder(order, reorderBtn);

    foot.appendChild(price);
    foot.appendChild(reorderBtn);

    card.appendChild(top);
    card.appendChild(foot);
    row.appendChild(card);
  }
}

function renderOrders(orders) {
  state.orders = Array.isArray(orders) ? orders : [];
  renderOrderAgain(state.orders);

  const el = $("orders-list");
  if (!el) return;
  if (state.orders.length === 0) {
    el.innerHTML = `<p class="muted">No orders yet.</p>`;
    return;
  }

  el.innerHTML = "";
  for (const o of state.orders.slice(0, 10)) {
    const card = document.createElement("div");
    card.className = "order-card";

    const head = document.createElement("div");
    head.className = "order-card-head";

    const idEl = document.createElement("strong");
    idEl.textContent = o.id;

    const status = document.createElement("span");
    status.className = "order-status";
    status.textContent = o.status;

    head.appendChild(idEl);
    head.appendChild(status);

    const meta = document.createElement("div");
    meta.className = "muted";
    meta.textContent = `${o.restaurant_name || o.restaurant_id} · ₹${o.total_amount} · ETA ${o.eta_minutes}m`;

    const foot = document.createElement("div");
    foot.className = "order-card-foot";

    const itemText = document.createElement("span");
    itemText.className = "muted";
    itemText.textContent = TwiggyBrowse.buildReorderItems(o)
      .map((i) => `${i.quantity}× ${i.dish_name}`)
      .join(", ");

    const reorderBtn = document.createElement("button");
    reorderBtn.type = "button";
    reorderBtn.className = "btn-reorder";
    reorderBtn.textContent = "Reorder";
    reorderBtn.onclick = () => reorderPastOrder(o, reorderBtn);

    foot.appendChild(itemText);
    foot.appendChild(reorderBtn);

    card.appendChild(head);
    card.appendChild(meta);
    card.appendChild(foot);
    el.appendChild(card);
  }
}

function renderProfile(user) {
  const allergyText = user.allergens.length ? ` · No ${user.allergens.join(", ")}` : "";
  $("header-city").textContent = user.city || "Select city";
  $("header-address").textContent = user.address || "Add delivery address";

  $("user-badge").textContent = `${user.diet}${allergyText} · Budget ₹${user.default_budget}`;
  $("user-badge").classList.remove("hidden");

  $("drawer-user-name").textContent = user.name;
  $("drawer-user-email").textContent = user.email;

  $("profile-summary").innerHTML = "";
  const lines = [
    `Name: ${user.name}`,
    `Diet: ${user.diet}`,
    `Allergens: ${user.allergens.length ? user.allergens.join(", ") : "None"}`,
    `City: ${user.city}`,
    `Address: ${user.address}`,
    `Default Budget: ₹${user.default_budget}`,
  ];
  for (const line of lines) {
    const div = document.createElement("div");
    div.textContent = line;
    $("profile-summary").appendChild(div);
  }

  // Pre-fill existing editable profile fields
  $("pf-city").value = user.city || "Bengaluru";
  $("pf-address").value = user.address || "";
  $("pf-diet").value = user.diet || "veg";
  $("pf-allergens").value = (user.allergens || []).join(", ");
  $("pf-budget").value = user.default_budget || 500;
}

function renderCategories() {
  const row = $("category-row");
  const resetBtn = $("category-reset-btn");
  if (!row) return;
  row.innerHTML = "";

  const categories = TwiggyBrowse.getVisibleCategories(state.user?.diet);
  if (resetBtn) {
    if (state.activeCategory) resetBtn.classList.remove("hidden");
    else resetBtn.classList.add("hidden");
  }

  for (const cat of categories) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `category-item${state.activeCategory === cat.query ? " active" : ""}`;
    btn.setAttribute("role", "listitem");

    const wrap = document.createElement("span");
    wrap.className = "category-img-wrap";

    const img = document.createElement("img");
    img.className = "category-img";
    img.loading = "lazy";
    img.src = cat.image;
    img.alt = cat.label;
    wrap.appendChild(img);

    const label = document.createElement("span");
    label.className = "category-label";
    label.textContent = cat.label;

    btn.appendChild(wrap);
    btn.appendChild(label);
    btn.onclick = async () => {
      const nextQuery = state.activeCategory === cat.query ? "" : cat.query;
      state.activeCategory = nextQuery;
      $("browse-search-input").value = nextQuery;
      updateSearchClearButton();
      renderCategories();
      await loadBrowse(nextQuery);
    };
    row.appendChild(btn);
  }
}

function renderOffers() {
  const carousel = $("offers-carousel");
  const dots = $("offers-dots");
  if (!carousel || !dots) return;

  carousel.innerHTML = "";
  dots.innerHTML = "";

  TwiggyBrowse.TWIGGY_OFFERS.forEach((offer, idx) => {
    const card = document.createElement("article");
    card.className = `offer-card tone-${offer.tone}`;

    const badge = document.createElement("span");
    badge.className = "offer-badge";
    badge.textContent = offer.badge;

    const title = document.createElement("h3");
    title.className = "offer-title";
    title.textContent = offer.title;

    const sub = document.createElement("p");
    sub.className = "offer-subtitle";
    sub.textContent = offer.subtitle;

    const cta = document.createElement("button");
    cta.type = "button";
    cta.className = "offer-cta";
    cta.textContent = offer.cta;
    cta.onclick = async () => {
      state.activeCategory = offer.query;
      $("browse-search-input").value = offer.query;
      updateSearchClearButton();
      renderCategories();
      await loadBrowse(offer.query);
      $("browse-title").scrollIntoView({ behavior: "smooth", block: "start" });
    };

    card.appendChild(badge);
    card.appendChild(title);
    card.appendChild(sub);
    card.appendChild(cta);
    carousel.appendChild(card);

    const dot = document.createElement("span");
    dot.className = `offer-dot${idx === 0 ? " active" : ""}`;
    dots.appendChild(dot);
  });

  carousel.onscroll = () => {
    const cards = carousel.querySelectorAll(".offer-card");
    if (!cards.length) return;
    const step = cards[0].offsetWidth + 12;
    const activeIdx = Math.min(cards.length - 1, Math.round(carousel.scrollLeft / step));
    dots.querySelectorAll(".offer-dot").forEach((d, i) => {
      d.classList.toggle("active", i === activeIdx);
    });
  };
}

function updateSearchClearButton() {
  const clearBtn = $("search-clear-btn");
  if (!clearBtn) return;
  if ($("browse-search-input").value.trim()) clearBtn.classList.remove("hidden");
  else clearBtn.classList.add("hidden");
}

function setActiveTab(tab) {
  state.activeTab = tab;
  const isHome = tab === "home";
  $("home-tab-view").classList.toggle("hidden", !isHome);
  $("orders-tab-view").classList.toggle("hidden", isHome);

  $("nav-home").classList.toggle("active", isHome);
  $("nav-search").classList.toggle("active", false);
  $("nav-orders").classList.toggle("active", !isHome);
  $("nav-account").classList.toggle("active", false);

  updateCartBar(state.lastCart);
}

function showDrawerPanel(panelId) {
  ["drawer-profile-panel", "profile-address-form", "profile-diet-form"].forEach((id) => {
    $(id).classList.toggle("hidden", id !== panelId);
  });
  $("pf-address-status").classList.add("hidden");
  $("pf-diet-status").classList.add("hidden");
}

function openProfileDrawer(panelId = "drawer-profile-panel") {
  showDrawerPanel(panelId);
  $("profile-backdrop").classList.remove("hidden");
  $("profile-drawer").classList.remove("hidden");
  $("nav-account").classList.add("active");
}

function closeProfileDrawer() {
  $("profile-backdrop").classList.add("hidden");
  $("profile-drawer").classList.add("hidden");
  $("nav-account").classList.remove("active");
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

function setVoiceStatus(text, kind = "") {
  const el = $("voice-status");
  if (!el) return;
  if (!text) {
    el.textContent = "";
    el.className = "voice-status hidden";
    return;
  }
  el.textContent = text;
  el.className = kind ? `voice-status ${kind}` : "voice-status";
}

function setListeningUI(active) {
  state.isListening = Boolean(active);
  const micBtn = $("voice-mic-btn");
  if (!micBtn) return;
  micBtn.classList.toggle("listening", state.isListening);
  micBtn.setAttribute("aria-pressed", state.isListening ? "true" : "false");
  micBtn.setAttribute("aria-label", state.isListening ? "Stop voice input" : "Start voice input");
  micBtn.title = state.isListening ? "Stop listening" : "Start voice input";
}

function stopListening() {
  if (state.recognition) {
    try {
      state.recognition.stop();
    } catch (_err) {
      // Ignore if already stopped
    }
  }
  setListeningUI(false);
}

function initVoiceControls() {
  const micBtn = $("voice-mic-btn");
  const speakerBtn = $("voice-speaker-toggle");
  const support = TwiggyVoice.getVoiceSupport(window);
  const note = TwiggyVoice.getSupportNote(support);

  if (!support.recognition && micBtn) {
    micBtn.classList.add("hidden");
  }
  if (!support.synthesis && speakerBtn) {
    speakerBtn.classList.add("hidden");
  }
  if (note) {
    setVoiceStatus(note);
  }

  if (speakerBtn && support.synthesis) {
    speakerBtn.onclick = () => {
      state.voiceOutputEnabled = !state.voiceOutputEnabled;
      speakerBtn.classList.toggle("active", state.voiceOutputEnabled);
      speakerBtn.setAttribute("aria-pressed", state.voiceOutputEnabled ? "true" : "false");
      speakerBtn.title = state.voiceOutputEnabled
        ? "Read replies aloud (on)"
        : "Read replies aloud (off)";
      speakerBtn.innerHTML = state.voiceOutputEnabled ? SPEAKER_ON_SVG : SPEAKER_OFF_SVG;
      if (!state.voiceOutputEnabled && window.speechSynthesis && typeof window.speechSynthesis.cancel === "function") {
        window.speechSynthesis.cancel();
      }
    };
  }

  if (micBtn && support.recognition) {
    const RecognitionCtor = TwiggyVoice.getRecognitionCtor(window);
    micBtn.onclick = () => {
      if (state.isListening) {
        stopListening();
        setVoiceStatus("Stopped listening. Edit the text if needed, then press Send.");
        return;
      }
      if (!support.secureContext) {
        setVoiceStatus(TwiggyVoice.getMicErrorMessage("insecure-context"), "error");
        return;
      }
      const recognition = new RecognitionCtor();
      recognition.lang = "en-IN";
      recognition.interimResults = false;
      recognition.continuous = false;
      state.recognition = recognition;

      recognition.onstart = () => {
        setListeningUI(true);
        setVoiceStatus("Listening... click the mic again to stop.", "listening");
      };
      recognition.onresult = (event) => {
        const result = event && event.results && event.results[0];
        const transcript = result && result[0] ? result[0].transcript : "";
        if (transcript) {
          const input = $("chat-text");
          input.value = TwiggyVoice.mergeTranscript(input.value, transcript);
          input.focus();
          setVoiceStatus("Transcript added. Edit if needed, then press Send.");
        }
      };
      recognition.onerror = (event) => {
        setListeningUI(false);
        setVoiceStatus(TwiggyVoice.getMicErrorMessage(event && event.error), "error");
      };
      recognition.onend = () => {
        setListeningUI(false);
      };

      try {
        recognition.start();
      } catch (_err) {
        setListeningUI(false);
        setVoiceStatus(TwiggyVoice.getMicErrorMessage("unknown"), "error");
      }
    };
  }
}

function closeChat() {
  stopListening();
  $("chat-widget").classList.add("hidden");
}

function renderBrowseGrid(restaurantsWithMenus, city) {
  $("browse-title").textContent = city ? `Restaurants near you in ${city}` : "Restaurants near you";
  const grid = $("restaurant-grid");
  const statusEl = $("browse-status");
  grid.innerHTML = "";

  if (!restaurantsWithMenus || restaurantsWithMenus.length === 0) {
    statusEl.textContent = "No restaurants with safe dishes match your filter right now.";
    statusEl.classList.remove("hidden");
    return;
  }
  statusEl.classList.add("hidden");

  // Show open restaurants first, closed ones greyed out after
  const sorted = restaurantsWithMenus.slice().sort((a, b) => {
    const aOpen = a.restaurant.is_open ? 1 : 0;
    const bOpen = b.restaurant.is_open ? 1 : 0;
    return bOpen - aOpen;
  });

  for (const entry of sorted) {
    const rest = entry.restaurant;
    const dishes = TwiggyBrowse.filterSafeDishes(entry.dishes || []);

    const card = document.createElement("article");
    card.className = `restaurant-card${rest.is_open ? "" : " is-closed"}`;

    const head = document.createElement("div");
    head.className = "rest-header";

    const restImg = document.createElement("img");
    restImg.className = "rest-photo";
    restImg.loading = "lazy";
    restImg.src = TwiggyBrowse.getRestaurantImagePath(rest, dishes);
    restImg.alt = rest.name;

    const titleWrap = document.createElement("div");
    titleWrap.className = "rest-title-wrap";

    const nameEl = document.createElement("h3");
    nameEl.className = "rest-name";
    nameEl.textContent = rest.name;

    const cuisineEl = document.createElement("div");
    cuisineEl.className = "rest-cuisine";
    cuisineEl.textContent = rest.cuisine;

    const meta = document.createElement("div");
    meta.className = "rest-meta";
    const etaText = rest.estimated_eta_minutes ? `${rest.estimated_eta_minutes} min` : "—";
    meta.innerHTML =
      `<span class="rating-badge">${STAR_SVG} ${rest.rating}</span>` +
      `<span>${etaText}</span>` +
      `<span>${TwiggyBrowse.formatPriceBand(rest.price_band)}</span>`;

    titleWrap.appendChild(nameEl);
    titleWrap.appendChild(cuisineEl);
    titleWrap.appendChild(meta);

    const statusPill = document.createElement("span");
    statusPill.className = `status-pill ${rest.is_open ? "open" : "closed"}`;
    statusPill.textContent = rest.is_open ? "Open" : "Closed";

    head.appendChild(restImg);
    head.appendChild(titleWrap);
    head.appendChild(statusPill);
    card.appendChild(head);

    if (!rest.is_open) {
      const closedNote = document.createElement("div");
      closedNote.className = "closed-note";
      closedNote.textContent = `Currently closed · Hours: ${rest.open_hours || "Check back later"}`;
      card.appendChild(closedNote);
      grid.appendChild(card);
      continue;
    }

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
        const { ok, data } = await addDishToCart(dish.id, 1);
        if (ok) {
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

    card.appendChild(dishList);
    grid.appendChild(card);
  }
}

async function loadBrowse(query = "") {
  const statusEl = $("browse-status");
  statusEl.textContent = "Loading restaurants near you...";
  statusEl.classList.remove("hidden");

  const city = state.user?.city || "";
  const params = new URLSearchParams({
    city,
    include_closed: "true",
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
  const restaurants = data.restaurants || [];

  const entries = await Promise.all(
    restaurants.map(async (rest) => {
      if (!rest.is_open) {
        return { restaurant: rest, dishes: [] };
      }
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

  renderBrowseGrid(entries.filter(Boolean), data.city || city);
}

async function saveProfilePatch(patch, statusElId) {
  const statusEl = $(statusElId);
  statusEl.classList.add("hidden");
  const res = await fetch("/api/profile", {
    method: "PATCH",
    headers: authHeaders(),
    body: JSON.stringify(patch),
  });
  const data = await res.json();
  if (!res.ok) {
    statusEl.textContent = data?.detail || "Could not save changes.";
    statusEl.style.color = "var(--danger)";
    statusEl.classList.remove("hidden");
    return;
  }
  state.user = data;
  renderProfile(state.user);
  renderCategories();
  statusEl.textContent = "Saved! Updating safe dishes...";
  statusEl.style.color = "var(--ok)";
  statusEl.classList.remove("hidden");
  await loadBrowse($("browse-search-input").value.trim());
}

async function loadWorkspace() {
  const me = await fetch("/api/profile", { headers: authHeaders() });
  if (!me.ok) {
    localStorage.removeItem("twiggy_token");
    state.token = "";
    $("auth-topbar").classList.remove("hidden");
    $("auth-view").classList.remove("hidden");
    $("app-view").classList.add("hidden");
    return;
  }
  state.user = await me.json();
  renderProfile(state.user);
  renderCategories();
  renderOffers();
  updateHelpBubbleVisibility();
  setActiveTab("home");

  $("auth-topbar").classList.add("hidden");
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

// Auth tabs & forms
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

// Header & search
$("header-location-btn").onclick = () => openProfileDrawer("profile-address-form");
$("profile-menu-btn").onclick = () => openProfileDrawer("drawer-profile-panel");
$("profile-close-btn").onclick = () => closeProfileDrawer();
$("profile-backdrop").onclick = () => closeProfileDrawer();

$("browse-search-input").oninput = () => updateSearchClearButton();
$("search-clear-btn").onclick = async () => {
  $("browse-search-input").value = "";
  state.activeCategory = "";
  updateSearchClearButton();
  renderCategories();
  await loadBrowse("");
};
$("category-reset-btn").onclick = async () => {
  $("browse-search-input").value = "";
  state.activeCategory = "";
  updateSearchClearButton();
  renderCategories();
  await loadBrowse("");
};
$("browse-search-form").onsubmit = async (e) => {
  e.preventDefault();
  const q = $("browse-search-input").value.trim();
  state.activeCategory = q;
  updateSearchClearButton();
  renderCategories();
  setActiveTab("home");
  await loadBrowse(q);
};

// Profile menu items
$("menu-track-order").onclick = () => {
  closeProfileDrawer();
  setActiveTab("orders");
  window.scrollTo({ top: 0, behavior: "smooth" });
};
$("menu-offers").onclick = () => {
  closeProfileDrawer();
  setActiveTab("home");
  $("offers-section").scrollIntoView({ behavior: "smooth", block: "start" });
};
$("menu-address").onclick = () => showDrawerPanel("profile-address-form");
$("menu-diet").onclick = () => showDrawerPanel("profile-diet-form");
$("menu-history").onclick = () => {
  closeProfileDrawer();
  setActiveTab("orders");
  window.scrollTo({ top: 0, behavior: "smooth" });
};
$("menu-settings").onclick = () => showDrawerPanel("drawer-profile-panel");
$("logout-btn").onclick = () => {
  localStorage.removeItem("twiggy_token");
  state.token = "";
  state.history = [];
  location.reload();
};

$("profile-address-form").onsubmit = async (e) => {
  e.preventDefault();
  await saveProfilePatch(
    {
      city: $("pf-city").value,
      address: $("pf-address").value.trim(),
    },
    "pf-address-status"
  );
};
$("profile-diet-form").onsubmit = async (e) => {
  e.preventDefault();
  const allergens = $("pf-allergens").value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  await saveProfilePatch(
    {
      diet: $("pf-diet").value,
      allergens,
      default_budget: parseInt($("pf-budget").value || "500", 10),
    },
    "pf-diet-status"
  );
};

// Bottom nav
$("nav-home").onclick = () => {
  setActiveTab("home");
  window.scrollTo({ top: 0, behavior: "smooth" });
};
$("nav-search").onclick = () => {
  setActiveTab("home");
  window.scrollTo({ top: 0, behavior: "smooth" });
  $("browse-search-input").focus();
};
$("nav-orders").onclick = async () => {
  setActiveTab("orders");
  window.scrollTo({ top: 0, behavior: "smooth" });
  const res = await fetch("/api/orders", { headers: authHeaders() });
  if (res.ok) renderOrders((await res.json()).orders);
};
$("nav-account").onclick = () => openProfileDrawer("drawer-profile-panel");
$("order-again-view-all").onclick = () => $("nav-orders").click();
$("cart-bar").onclick = () => $("nav-orders").click();

// Cart & orders actions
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

// Floating Genie chat button
$("genie-fab").onclick = () => openChat();
$("genie-help-bubble").onclick = () => openChat();
$("chat-close-btn").onclick = () => closeChat();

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
        TwiggyVoice.speakReplyIfEnabled(window, state.voiceOutputEnabled, evt.type, evt.content);
      } else if (evt.type === "done") {
        if (evt.cart) renderCart(evt.cart);
        const ordRes = await fetch("/api/orders", { headers: authHeaders() });
        if (ordRes.ok) renderOrders((await ordRes.json()).orders);
      } else if (evt.type === "error") {
        appendMessage("assistant", `Error: ${evt.error}`);
      }
    }
  }
};

initVoiceControls();

if (state.token) {
  loadWorkspace();
}
