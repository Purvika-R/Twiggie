(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.TwiggyTrace = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  function createNameCache() {
    return { dishes: {}, restaurants: {} };
  }

  function normId(id) {
    return typeof id === "string" ? id.trim().toUpperCase() : "";
  }

  function recordNamesFromResult(result, cache) {
    if (!result || typeof result !== "object" || !cache) return cache;

    if (result.restaurant && typeof result.restaurant === "object") {
      const rid = normId(result.restaurant.id);
      if (rid && result.restaurant.name) {
        cache.restaurants[rid] = String(result.restaurant.name);
      }
    }

    if (result.restaurant_id && result.restaurant_name) {
      const rid = normId(result.restaurant_id);
      if (rid && result.restaurant_name !== "Multiple restaurants") {
        cache.restaurants[rid] = String(result.restaurant_name);
      }
    }

    if (Array.isArray(result.restaurants)) {
      for (const r of result.restaurants) {
        if (!r || typeof r !== "object") continue;
        const rid = normId(r.id);
        if (rid && r.name) {
          cache.restaurants[rid] = String(r.name);
        }
      }
    }

    if (Array.isArray(result.dishes)) {
      for (const d of result.dishes) {
        if (!d || typeof d !== "object") continue;
        const did = normId(d.id || d.dish_id);
        const dname = d.name || d.dish_name;
        if (did && dname) {
          cache.dishes[did] = String(dname);
        }
        const rid = normId(d.restaurant_id);
        if (rid && d.restaurant_name) {
          cache.restaurants[rid] = String(d.restaurant_name);
        }
      }
    }

    if (Array.isArray(result.items)) {
      for (const item of result.items) {
        if (!item || typeof item !== "object") continue;
        const did = normId(item.dish_id || item.id);
        const dname = item.dish_name || item.name;
        if (did && dname) {
          cache.dishes[did] = String(dname);
        }
        const rid = normId(item.restaurant_id);
        if (rid && item.restaurant_name) {
          cache.restaurants[rid] = String(item.restaurant_name);
        }
      }
    }

    return cache;
  }

  function lookupDishName(dishId, result, cache) {
    const id = normId(dishId);
    if (!id) return null;

    if (result && typeof result === "object") {
      if (Array.isArray(result.items)) {
        const hit = result.items.find((i) => i && normId(i.dish_id || i.id) === id);
        if (hit && (hit.dish_name || hit.name)) {
          return String(hit.dish_name || hit.name);
        }
      }
      if (Array.isArray(result.dishes)) {
        const hit = result.dishes.find((d) => d && normId(d.id || d.dish_id) === id);
        if (hit && (hit.name || hit.dish_name)) {
          return String(hit.name || hit.dish_name);
        }
      }
    }

    if (cache && cache.dishes && cache.dishes[id]) {
      return cache.dishes[id];
    }
    return null;
  }

  function lookupRestaurantName(restaurantId, result, cache) {
    const id = normId(restaurantId);

    if (result && typeof result === "object") {
      if (result.restaurant && typeof result.restaurant === "object") {
        if ((!id || normId(result.restaurant.id) === id) && result.restaurant.name) {
          return String(result.restaurant.name);
        }
      }
      if (result.restaurant_name && (!id || normId(result.restaurant_id) === id)) {
        return String(result.restaurant_name);
      }
      if (id && Array.isArray(result.restaurants)) {
        const hit = result.restaurants.find((r) => r && normId(r.id) === id);
        if (hit && hit.name) {
          return String(hit.name);
        }
      }
    }

    if (id && cache && cache.restaurants && cache.restaurants[id]) {
      return cache.restaurants[id];
    }
    return null;
  }

  function cleanText(val) {
    return typeof val === "string" ? val.trim() : "";
  }

  function formatToolSummary(name, args, result, cache) {
    const a = args && typeof args === "object" ? args : {};

    switch (name) {
      case "search_restaurants": {
        const city = cleanText(result && result.city) || cleanText(a.city);
        const query = cleanText(a.query);
        const cuisine = cleanText(a.cuisine);
        const topic = query || cuisine;
        if (city && topic) return `Searching ${city} restaurants for ${topic}`;
        if (city) return `Searching ${city} restaurants`;
        if (topic) return `Searching restaurants for ${topic}`;
        return "Searching restaurants";
      }
      case "get_menu": {
        const restName = lookupRestaurantName(a.restaurant_id, result, cache);
        return restName ? `Checking menu at ${restName}` : "Checking restaurant menu";
      }
      case "get_cart":
      case "view_cart":
        return "Checking your cart";
      case "add_to_cart": {
        const dishName = lookupDishName(a.dish_id, result, cache);
        return dishName ? `Adding ${dishName} to your cart` : "Adding item to your cart";
      }
      case "update_cart_item": {
        const dishName = lookupDishName(a.dish_id, result, cache);
        if (Number(a.quantity) === 0) {
          return dishName ? `Removing ${dishName} from your cart` : "Removing item from your cart";
        }
        return dishName ? `Updating ${dishName} in your cart` : "Updating item in your cart";
      }
      case "remove_from_cart": {
        const dishName = lookupDishName(a.dish_id, result, cache);
        return dishName ? `Removing ${dishName} from your cart` : "Removing item from your cart";
      }
      case "clear_cart":
        return "Clearing your cart";
      case "preview_order":
        return "Preparing your order preview";
      case "place_order":
        return "Placing your order";
      case "track_order":
        return "Checking order status";
      case "cancel_order":
        return "Cancelling your order";
      case "get_profile":
        return "Checking your profile";
      default:
        return `Running ${name || "tool"}`;
    }
  }

  function formatToolOutcome(result) {
    if (result && result.ok === true) {
      return { status: "done", text: "Done" };
    }
    const reason =
      (result && (result.error || result.message || result.error_code)) ||
      "Unknown error";
    return { status: "failed", text: `Failed: ${String(reason)}` };
  }

  function formatRawDetails(name, args, result, hasResult) {
    const payload = {
      tool: name || "",
      arguments: args && typeof args === "object" ? args : {},
      result: hasResult ? result : "Pending...",
    };
    return JSON.stringify(payload, null, 2);
  }

  return {
    createNameCache,
    recordNamesFromResult,
    lookupDishName,
    lookupRestaurantName,
    formatToolSummary,
    formatToolOutcome,
    formatRawDetails,
  };
});
