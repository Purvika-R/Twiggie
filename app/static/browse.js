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
    getDishCategory,
    getDishImagePath,
    formatPriceBand,
    filterSafeDishes,
    shouldShowHelpBubble,
    markChatOpened,
  };
});
