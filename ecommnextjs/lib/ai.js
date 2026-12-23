import api from "@/utils/axios";

const GUEST_ID_KEY = "nexcart_ai_guest_session_id";

export function getGuestSessionId() {
  if (typeof window === "undefined") return null;
  let id = window.localStorage.getItem(GUEST_ID_KEY);
  if (!id) {
    id =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID().replace(/-/g, "")
        : `g_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
    window.localStorage.setItem(GUEST_ID_KEY, id);
  }
  return id;
}

export const aiService = {
  health() {
    return api.get("/api/ai/health");
  },
  search(params = {}) {
    return api.get("/api/ai/search", { params });
  },
  similarProducts(slug, limit = 4) {
    return api.get(`/api/ai/products/${encodeURIComponent(slug)}/similar`, {
      params: { limit },
    });
  },
  listConversations(guestSessionId) {
    return api.get("/api/ai/conversations", {
      params: guestSessionId ? { guest_session_id: guestSessionId } : {},
    });
  },
  getConversation(id, guestSessionId) {
    return api.get(`/api/ai/conversations/${id}`, {
      params: guestSessionId ? { guest_session_id: guestSessionId } : {},
    });
  },
  deleteConversation(id, guestSessionId) {
    return api.delete(`/api/ai/conversations/${id}`, {
      params: guestSessionId ? { guest_session_id: guestSessionId } : {},
    });
  },
  submitFeedback(messageId, rating, note, guestSessionId) {
    return api.post(
      `/api/ai/messages/${messageId}/feedback`,
      { rating, note: note || null },
      { params: guestSessionId ? { guest_session_id: guestSessionId } : {} }
    );
  },
  adminOverview() {
    return api.get("/api/ai/analytics/overview");
  },
  adminReindex(force = false) {
    return api.post("/api/ai/reindex", null, { params: { force } });
  },
  adminListEvals() {
    return api.get("/api/ai/evals");
  },
  adminRunEval() {
    return api.post("/api/ai/evals/run");
  },
};

export async function streamChatMessage({
  message,
  conversationId,
  guestSessionId,
  currentProductSlug,
  onEvent,
  signal,
}) {
  const response = await fetch("/api/ai/chat/stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    credentials: "include",
    signal,
    body: JSON.stringify({
      message,
      conversation_id: conversationId || null,
      guest_session_id: guestSessionId || null,
      current_product_slug: currentProductSlug || null,
    }),
  });

  if (!response.ok) {
    let detail = "Could not reach NexCart Assistant right now.";
    try {
      const errJson = await response.json();
      detail = errJson?.detail || detail;
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      const trimmed = block.trim();
      if (!trimmed) continue;
      let eventType = "message";
      const dataLines = [];
      for (const line of trimmed.split("\n")) {
        if (line.startsWith("event:")) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (!dataLines.length) continue;
      try {
        const parsed = JSON.parse(dataLines.join("\n"));
        onEvent?.(eventType, parsed);
      } catch {
        // skip malformed chunk
      }
    }
  }
}

export const TOOL_LABELS = {
  hybrid_search_products: "Catalog search",
  compare_products: "Comparing items",
  build_budget_bundle: "Bundle builder",
  search_store_policies: "Store policies",
  get_cart_summary: "Checking bag",
  add_to_cart: "Added to bag",
  remove_from_cart: "Updated bag",
  get_my_orders: "Order status",
  cancel_my_order: "Cancel order",
};
