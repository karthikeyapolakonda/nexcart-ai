export function cn(...classes) {
  return classes.filter(Boolean).join(" ");
}

export function getApiBaseUrl() {
  return (process.env.NEXT_PUBLIC_API_BASE_URL || "").replace(/\/$/, "");
}

export function getProductImageUrl(imageUrl) {
  if (!imageUrl) return "/placeholder.svg";
  if (/^https?:\/\//i.test(imageUrl)) return imageUrl;
  const normalizedPath = imageUrl.replace(/\\/g, "/").replace(/^\//, "");
  const baseUrl = getApiBaseUrl();
  return baseUrl ? `${baseUrl}/${normalizedPath}` : `/${normalizedPath}`;
}

export function formatCurrency(value) {
  const amount = Number(value || 0);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: amount % 1 === 0 ? 0 : 2,
  }).format(amount);
}

export function formatDateTime(value) {
  if (!value) return "Not available";
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function getErrorMessage(error, fallback = "Something went wrong. Please try again.") {
  const detail = error?.response?.data?.detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg || item.message || String(item)).join(", ");
  }
  if (typeof detail === "string") return detail;
  if (detail?.msg) return detail.msg;
  return fallback;
}

export function toTitleCase(value) {
  if (!value) return "Unknown";
  return String(value)
    .replace(/[_-]/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function compactText(value, length = 120) {
  if (!value) return "";
  return value.length > length ? `${value.slice(0, length).trim()}...` : value;
}
