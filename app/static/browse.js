(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.TwiggyBrowse = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const CHAT_OPENED_KEY = "twiggy_chat_opened_once";

  const CATEGORY_RULES = [
    {
      category: "sweets",
      keywords: [
        "gulab",
        "jamun",
        "rasmalai",
        "custard",
        "chocolate",
        "dessert",
        "sweet",
        "cake",
        "brownie",
        "kheer",
        "halwa",
        "payasam",
        "ladoo",
        "barfi",
        "jalebi",
        "ice cream",
        "mithai",
      ],
    },
    {
      category: "dosa",
      keywords: ["dosa", "idli", "vada", "uttapam", "rava", "upma", "pongal", "appam", "mysore"],
    },
    {
      category: "biryani",
      keywords: ["biryani", "pulao", "hyderabadi", "dum rice", "jeera rice", "fried rice", "rice"],
    },
    {
      category: "paneer",
      keywords: ["paneer", "palak paneer", "kadhai paneer"],
    },
    {
      category: "seafood",
      keywords: ["prawn", "fish", "crab", "coastal", "shrimp", "lobster", "squid"],
    },
    {
      category: "chicken",
      keywords: ["chicken", "mutton", "kebab", "tandoori", "lamb", "tikka"],
    },
    {
      category: "salad",
      keywords: ["salad", "quinoa", "sprouts", "millet", "khichdi", "bowl"],
    },
    {
      category: "chaat",
      keywords: ["chaat", "bhel", "pani puri", "sev puri", "puri", "pav bhaji", "bhaji", "samosa"],
    },
    {
      category: "chinese",
      keywords: ["manchurian", "noodle", "hakka", "schezwan", "momo", "chilli"],
    },
    {
      category: "curry",
      keywords: ["curry", "thali", "dal", "rajma", "chole", "korma", "gravy", "masala"],
    },
  ];

  function getDishCategory(dishName) {
    const text = typeof dishName === "string" ? dishName.toLowerCase() : "";
    if (!text.trim()) return "placeholder";
    for (const rule of CATEGORY_RULES) {
      if (rule.keywords.some((kw) => text.includes(kw))) {
        return rule.category;
      }
    }
    return "placeholder";
  }

  function getDishImagePath(dishName) {
    const cat = getDishCategory(dishName);
    return `/static/images/${cat}.svg`;
  }

  const CATEGORY_ITEMS = [
    { id: "dosa", label: "Dosa", query: "dosa", image: "/static/images/dosa.svg", nonVeg: false },
    { id: "biryani", label: "Biryani", query: "biryani", image: "/static/images/biryani.svg", nonVeg: false },
    { id: "paneer", label: "Paneer", query: "paneer", image: "/static/images/paneer.svg", nonVeg: false },
    { id: "sweets", label: "Sweets", query: "sweet", image: "/static/images/sweets.svg", nonVeg: false },
    { id: "chaat", label: "Chaat", query: "chaat", image: "/static/images/chaat.svg", nonVeg: false },
    { id: "curry", label: "Curry", query: "curry", image: "/static/images/curry.svg", nonVeg: false },
    { id: "salad", label: "Bowls", query: "salad", image: "/static/images/salad.svg", nonVeg: false },
    { id: "chinese", label: "Chinese", query: "noodle", image: "/static/images/chinese.svg", nonVeg: false },
    { id: "chicken", label: "Grill", query: "chicken", image: "/static/images/chicken.svg", nonVeg: true },
    { id: "seafood", label: "Seafood", query: "fish", image: "/static/images/seafood.svg", nonVeg: true },
  ];

  const TWIGGY_OFFERS = [
    {
      id: "offer-safe",
      badge: "GENIE PICK",
      title: "Safe meals, tailored to you",
      subtitle: "Every dish is filtered for your diet and allergens automatically.",
      cta: "Explore safe picks",
      query: "",
      tone: "accent",
    },
    {
      id: "offer-quick",
      badge: "UNDER 30 MIN",
      title: "Fast bites when you are hungry",
      subtitle: "Hot dosas, rolls, and bowls delivered straight from open kitchens.",
      cta: "Browse Dosa",
      query: "dosa",
      tone: "warm",
    },
    {
      id: "offer-biryani",
      badge: "FLAT 20% OFF",
      title: "Twiggy Feast on Biryani & Curries",
      subtitle: "Use code TWIGGY20 on eligible orders above ₹299. Terms apply.",
      cta: "See Biryani",
      query: "biryani",
      tone: "soft",
    },
  ];

  function getVisibleCategories(diet) {
    const normalized = typeof diet === "string" ? diet.toLowerCase() : "";
    const hideNonVeg = normalized === "veg" || normalized === "jain" || normalized === "eggetarian";
    return hideNonVeg ? CATEGORY_ITEMS.filter((c) => !c.nonVeg) : CATEGORY_ITEMS.slice();
  }

  function getRestaurantImagePath(restaurant, dishes) {
    const candidates = [];
    if (restaurant) {
      if (restaurant.cuisine) candidates.push(String(restaurant.cuisine));
      if (restaurant.name) candidates.push(String(restaurant.name));
    }
    if (Array.isArray(dishes) && dishes.length > 0 && dishes[0] && dishes[0].name) {
      candidates.push(String(dishes[0].name));
    }
    for (const text of candidates) {
      const cat = getDishCategory(text);
      if (cat !== "placeholder") {
        return `/static/images/${cat}.svg`;
      }
    }
    return "/static/images/placeholder.svg";
  }

  function buildReorderItems(order) {
    if (!order || !Array.isArray(order.items)) return [];
    return order.items
      .filter((item) => item && item.dish_id)
      .map((item) => ({
        dish_id: String(item.dish_id),
        quantity: Math.max(1, Number(item.quantity) || 1),
        dish_name: item.dish_name || item.name || item.dish_id,
      }));
  }

  function formatPriceBand(priceBand) {
    const n = Number(priceBand);
    if (!Number.isFinite(n) || n < 1) return "₹";
    return "₹".repeat(Math.min(4, Math.round(n)));
  }

  function filterSafeDishes(dishes) {
    if (!Array.isArray(dishes)) return [];
    return dishes.filter((d) => d && d.safe_for_user === true);
  }

  function shouldShowHelpBubble(storage) {
    try {
      return !(storage && storage.getItem(CHAT_OPENED_KEY) === "1");
    } catch (_err) {
      return true;
    }
  }

  function markChatOpened(storage) {
    try {
      if (storage && typeof storage.setItem === "function") {
        storage.setItem(CHAT_OPENED_KEY, "1");
      }
    } catch (_err) {
      // Ignore storage errors (private mode / quota)
    }
  }

  return {
    CHAT_OPENED_KEY,
    CATEGORY_RULES,
    CATEGORY_ITEMS,
    TWIGGY_OFFERS,
    getDishCategory,
    getDishImagePath,
    getVisibleCategories,
    getRestaurantImagePath,
    buildReorderItems,
    formatPriceBand,
    filterSafeDishes,
    shouldShowHelpBubble,
    markChatOpened,
  };
});
