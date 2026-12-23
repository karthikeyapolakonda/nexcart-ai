// Deterministic storefront presentation helpers (hydration-safe, consistent across SSR & CSR)

function hashString(str = "") {
  let h = 2166136261;
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

export function getProductMeta(product) {
  const seed = hashString(product?.slug || product?.title || String(product?.id || 1));
  const ratingSteps = [4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 4.6, 4.7, 4.8];
  const rating = ratingSteps[seed % ratingSteps.length];
  const reviewCount = 42 + (seed % 780);
  const price = Number(product?.price || 0);
  const discountOptions = [10, 12, 15, 18, 20, 22, 0, 14, 16];
  const discountPct = discountOptions[(seed >> 3) % discountOptions.length];
  const mrp = discountPct > 0 ? Math.round((price / (1 - discountPct / 100)) / 100) * 100 - 1 : price;
  const freeShipping = price >= 999;
  const isBestseller = seed % 5 === 0;
  const isNew = seed % 7 === 1;

  return {
    rating,
    reviewCount,
    discountPct: mrp > price ? Math.round(((mrp - price) / mrp) * 100) : 0,
    mrp: mrp > price ? mrp : null,
    freeShipping,
    isBestseller,
    isNew,
  };
}

export const CATEGORY_STYLE = {
  Audio: { subtitle: "ANC, earbuds & speakers", accent: "from-slate-900 to-emerald-950" },
  Electronics: { subtitle: "Chargers, hubs & displays", accent: "from-slate-900 to-sky-950" },
  Workspaces: { subtitle: "Ergonomic desk systems", accent: "from-zinc-900 to-slate-800" },
  "Fitness & Outdoors": { subtitle: "Wearables & active gear", accent: "from-emerald-950 to-teal-900" },
  "Home & Living": { subtitle: "Coffee, air & ambiance", accent: "from-stone-900 to-amber-950" },
  "Smart Home": { subtitle: "Ambient lighting & safety", accent: "from-indigo-950 to-slate-900" },
  Accessories: { subtitle: "Carry, watches & shades", accent: "from-neutral-900 to-zinc-800" },
  Photography: { subtitle: "Phones, tripods & lights", accent: "from-slate-950 to-violet-950" },
  Kitchen: { subtitle: "Appliances & daily prep", accent: "from-zinc-900 to-orange-950" },
  Fragrances: { subtitle: "Signature scents & EDPs", accent: "from-stone-900 to-rose-950" },
};

export function getEstimatedDelivery() {
  const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const now = new Date();
  const minD = new Date(now.getTime() + 2 * 86400000);
  const maxD = new Date(now.getTime() + 4 * 86400000);
  return `${days[minD.getDay()]}, ${minD.getDate()} ${months[minD.getMonth()]} – ${maxD.getDate()} ${months[maxD.getMonth()]}`;
}
