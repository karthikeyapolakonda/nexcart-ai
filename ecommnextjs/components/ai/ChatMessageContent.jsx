"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Package,
  ShieldCheck,
  ShoppingBag,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import Badge from "@/components/ui/Badge";
import { useToast } from "@/components/providers/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { useStorefront } from "@/context/StorefrontContext";
import { TOOL_LABELS, aiService } from "@/lib/ai";
import { cn, formatCurrency, getErrorMessage, getProductImageUrl } from "@/lib/utils";

export default function ChatMessageContent({
  message,
  guestSessionId,
  onFollowupClick,
  compact = false,
}) {
  const { user } = useAuth();
  const { quickAddToCart } = useStorefront();
  const router = useRouter();
  const toast = useToast();
  const [showCitations, setShowCitations] = useState(false);
  const [addingId, setAddingId] = useState(null);
  const [rating, setRating] = useState(message.rating || null);

  const cards = message.cards || message.cards_json || {};
  const products = cards.products || [];
  const comparison = cards.comparison || [];
  const bundle = cards.bundle || null;
  const orders = cards.orders || [];
  const citations = message.citations || message.citations_json || [];
  const toolCalls = message.tool_calls || message.tool_calls_json || [];

  const handleAddToCart = async (product) => {
    if (!user) {
      router.push(`/login?redirect=/product/${product.slug}`);
      return;
    }
    setAddingId(product.id);
    try {
      await quickAddToCart(product, 1);
    } catch (err) {
      toast.error("Could not add item", getErrorMessage(err));
    } finally {
      setAddingId(null);
    }
  };

  const handleFeedback = async (value) => {
    if (!message.id || message.isStreaming || String(message.id).startsWith("temp-")) return;
    try {
      await aiService.submitFeedback(message.id, value, null, guestSessionId);
      setRating(value);
      toast.info("Thanks for the feedback!", value === 1 ? "Glad that helped." : "We'll keep improving.");
    } catch (err) {
      toast.error("Feedback failed", getErrorMessage(err));
    }
  };

  if (message.role === "user") {
    return (
      <div className="flex justify-end animate-float-in">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-slate-950 px-4 py-2.5 text-sm leading-6 text-white shadow-sm">
          {message.content}
        </div>
      </div>
    );
  }

  const isCartMutation =
    Boolean(cards.cart) ||
    toolCalls.some((t) => t.tool === "add_to_cart" || t.tool === "remove_from_cart");
  const showProductCards =
    products.length > 0 &&
    !isCartMutation &&
    !bundle &&
    comparison.length < 2 &&
    orders.length === 0;

  return (
    <div className="space-y-3 animate-float-in">
      {/* Subtle Live Activity Pills */}
      {toolCalls.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {toolCalls.map((tc, idx) => (
            <span
              key={`${tc.tool}-${idx}`}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
                tc.status === "running"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : tc.ok === false
                    ? "border-amber-200 bg-amber-50 text-amber-700"
                    : "border-slate-200/80 bg-white text-slate-600"
              )}
            >
              {tc.status === "running" ? (
                <span className="h-1.5 w-1.5 animate-ping rounded-full bg-emerald-500" />
              ) : (
                <CheckCircle2 className="h-3 w-3 text-emerald-600" />
              )}
              <span>{TOOL_LABELS[tc.tool] || "Checked catalog"}</span>
            </span>
          ))}
        </div>
      )}

      {/* Safety Notice */}
      {message.guardrail_triggered && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
          <ShieldCheck className="h-4 w-4 shrink-0 text-amber-600" />
          <span>Protected by NexCart Safety — restricted request blocked.</span>
        </div>
      )}

      {/* Assistant Bubble */}
      <div className="rounded-2xl rounded-tl-md border border-slate-200/90 bg-white px-4 py-3.5 text-sm leading-6 text-slate-800 shadow-xs">
        {message.content ? (
          <div className="space-y-2 break-words">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                p: ({ children }) => <p className="leading-6">{children}</p>,
                ul: ({ children }) => <ul className="list-disc space-y-1 pl-5">{children}</ul>,
                ol: ({ children }) => <ol className="list-decimal space-y-1 pl-5">{children}</ol>,
                strong: ({ children }) => <strong className="font-semibold text-slate-950">{children}</strong>,
                a: ({ href, children }) => (
                  <Link href={href || "#"} className="font-semibold text-emerald-700 underline underline-offset-2 hover:text-emerald-800">
                    {children}
                  </Link>
                ),
                table: ({ children }) => (
                  <div className="my-2 overflow-x-auto rounded-xl border border-slate-200">
                    <table className="w-full text-left text-xs">{children}</table>
                  </div>
                ),
                th: ({ children }) => <th className="bg-slate-50 px-2.5 py-2 font-semibold text-slate-700">{children}</th>,
                td: ({ children }) => <td className="border-t border-slate-100 px-2.5 py-1.5 text-slate-700">{children}</td>,
                code: ({ children }) => (
                  <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-xs text-slate-900">
                    {children}
                  </code>
                ),
              }}
            >
              {message.content}
            </ReactMarkdown>
            {message.isStreaming && (
              <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-emerald-600 align-middle" />
            )}
          </div>
        ) : (
          <div className="flex items-center gap-2 py-0.5 text-xs text-slate-500">
            <span className="flex gap-1">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:0ms]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:120ms]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-500 [animation-delay:240ms]" />
            </span>
            <span>Finding the best matches...</span>
          </div>
        )}

        {/* Clean Subtle Footer (zero model names / tech clutter!) */}
        {!message.isStreaming && message.content && (
          <div className="mt-3 flex items-center justify-between gap-2 border-t border-slate-100 pt-2 text-[11px] text-slate-400">
            <div className="flex items-center gap-2">
              {citations.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowCitations((v) => !v)}
                  className="inline-flex items-center gap-0.5 rounded-full bg-slate-100 px-2 py-0.5 font-medium text-slate-600 transition hover:bg-slate-200"
                >
                  {citations.length} source{citations.length > 1 ? "s" : ""}
                  {showCitations ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                </button>
              )}
              {!message.guardrail_triggered &&
                citations.length > 0 &&
                message.grounding_score !== undefined &&
                message.grounding_score !== null &&
                message.grounding_score >= 0.7 && (
                  <span className="inline-flex items-center gap-1 text-emerald-700">
                    <CheckCircle2 className="h-3 w-3" /> Verified on catalog
                  </span>
                )}
            </div>

            {message.id && !String(message.id).startsWith("temp-") && (
              <div className="flex items-center gap-0.5">
                <button
                  type="button"
                  onClick={() => handleFeedback(1)}
                  aria-label="Helpful"
                  className={cn(
                    "rounded-full p-1 transition hover:bg-emerald-50",
                    rating === 1 ? "text-emerald-600" : "text-slate-400"
                  )}
                >
                  <ThumbsUp className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => handleFeedback(-1)}
                  aria-label="Not helpful"
                  className={cn(
                    "rounded-full p-1 transition hover:bg-rose-50",
                    rating === -1 ? "text-rose-600" : "text-slate-400"
                  )}
                >
                  <ThumbsDown className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>
        )}

        {/* Expandable Sources Drawer */}
        {showCitations && citations.length > 0 && (
          <div className="mt-2.5 space-y-2 rounded-xl border border-slate-100 bg-slate-50 p-2.5 text-xs">
            {citations.map((c) => (
              <div key={c.tag} className="rounded-lg border border-slate-200/70 bg-white p-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">
                    [{c.tag}] {c.title}
                    {c.section ? ` — ${c.section}` : ""}
                  </span>
                </div>
                <p className="mt-0.5 line-clamp-2 text-slate-500">{c.snippet}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Budget Bundle Card */}
      {bundle && bundle.items && bundle.items.length > 0 && (
        <div className="rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-white p-4 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">
                Curated Bundle
              </p>
              <p className="text-sm font-bold text-slate-950">{bundle.use_case}</p>
            </div>
            <div className="text-right">
              <p className="text-lg font-black text-slate-950">{formatCurrency(bundle.total_price)}</p>
              <p className="text-[11px] text-emerald-800">
                {formatCurrency(bundle.remaining_budget)} under {formatCurrency(bundle.max_budget)} budget
              </p>
            </div>
          </div>
          <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-emerald-100">
            <div
              className="h-full rounded-full bg-emerald-600 transition-all"
              style={{ width: `${Math.min(100, (bundle.total_price / Math.max(1, bundle.max_budget)) * 100)}%` }}
            />
          </div>
          {bundle.free_shipping_eligible && (
            <p className="mt-2 flex items-center gap-1 text-[11px] font-semibold text-emerald-800">
              <CheckCircle2 className="h-3.5 w-3.5" /> Free express shipping unlocked
            </p>
          )}
        </div>
      )}

      {/* Comparison Matrix */}
      {comparison.length >= 2 && (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
          <table className="w-full min-w-[400px] text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className="px-3 py-2.5 font-semibold text-slate-500">Feature</th>
                {comparison.map((p) => (
                  <th key={p.id} className="px-3 py-2.5 font-bold text-slate-950">
                    <Link href={`/product/${p.slug}`} className="hover:text-emerald-700 hover:underline">
                      {p.title}
                    </Link>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              <tr>
                <td className="px-3 py-2 font-medium text-slate-500">Price</td>
                {comparison.map((p) => (
                  <td key={p.id} className="px-3 py-2 font-bold text-slate-950">{formatCurrency(p.price)}</td>
                ))}
              </tr>
              <tr>
                <td className="px-3 py-2 font-medium text-slate-500">Availability</td>
                {comparison.map((p) => (
                  <td key={p.id} className="px-3 py-2">
                    <Badge status={p.stock_quantity <= 0 ? "failed" : p.stock_quantity <= 5 ? "pending" : "success"}>
                      {p.stock_quantity <= 0 ? "Sold out" : `${p.stock_quantity} left`}
                    </Badge>
                  </td>
                ))}
              </tr>
              <tr>
                <td className="px-3 py-2 font-medium text-slate-500">Category</td>
                {comparison.map((p) => (
                  <td key={p.id} className="px-3 py-2 text-slate-700">
                    {(p.categories || []).map((c) => c.name).join(", ") || "General"}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      )}

      {/* Rich Inline Product Cards (only for direct product discovery results) */}
      {showProductCards && (
        <div className={cn("grid gap-2.5", compact ? "grid-cols-1" : "grid-cols-1 sm:grid-cols-2")}>
          {products.slice(0, compact ? 3 : 4).map((p) => (
            <div
              key={p.id}
              className="flex gap-3 rounded-2xl border border-slate-200/90 bg-white p-2.5 shadow-xs transition hover:border-emerald-300 hover:shadow-md"
            >
              <Link
                href={`/product/${p.slug}`}
                className="h-20 w-24 shrink-0 overflow-hidden rounded-xl bg-[#f3f4f6]"
              >
                <img
                  src={getProductImageUrl(p.image_url)}
                  alt={p.title}
                  className="h-full w-full object-cover"
                />
              </Link>
              <div className="flex min-w-0 flex-1 flex-col justify-between">
                <div>
                  <Link
                    href={`/product/${p.slug}`}
                    className="line-clamp-1 text-xs font-bold text-slate-950 hover:text-emerald-700"
                  >
                    {p.title}
                  </Link>
                  <div className="mt-0.5 flex items-center gap-2">
                    <span className="text-sm font-extrabold text-slate-950">{formatCurrency(p.price)}</span>
                    {p.stock_quantity <= 0 ? (
                      <span className="text-[10px] font-semibold text-rose-600">Sold out</span>
                    ) : p.stock_quantity <= 5 ? (
                      <span className="text-[10px] font-semibold text-amber-600">{p.stock_quantity} left</span>
                    ) : null}
                  </div>
                </div>
                <div className="mt-2 flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={addingId === p.id || p.stock_quantity <= 0}
                    onClick={() => handleAddToCart(p)}
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-950 px-2.5 py-1.5 text-[11px] font-semibold text-white transition hover:bg-emerald-700 disabled:bg-slate-200 disabled:text-slate-500"
                  >
                    <ShoppingBag className="h-3 w-3" />
                    {addingId === p.id ? "Adding..." : p.stock_quantity <= 0 ? "Out" : "Add to bag"}
                  </button>
                  <Link
                    href={`/product/${p.slug}`}
                    className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    View
                  </Link>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Order Cards */}
      {orders.length > 0 && (
        <div className="space-y-2">
          {orders.map((o) => (
            <div key={o.id} className="rounded-2xl border border-slate-200 bg-white p-3.5 shadow-xs">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Package className="h-4 w-4 text-emerald-600" />
                  <Link href={`/user/order/${o.id}`} className="text-xs font-bold text-slate-950 hover:underline">
                    Order #{o.id}
                  </Link>
                </div>
                <Badge status={o.shipping_status}>{o.shipping_status}</Badge>
              </div>
              <p className="mt-1 text-xs text-slate-600">
                Total: <strong className="text-slate-950">{formatCurrency(o.total_price)}</strong>
                {o.items?.length ? ` · ${o.items.map((i) => `${i.quantity}× ${i.title}`).join(", ")}` : ""}
              </p>
            </div>
          ))}
        </div>
      )}

      {/* Suggested Follow-ups */}
      {onFollowupClick && !message.isStreaming && message.suggested_followups?.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-0.5">
          {message.suggested_followups.map((chip) => (
            <button
              key={chip}
              type="button"
              onClick={() => onFollowupClick(chip)}
              className="rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium text-slate-700 transition hover:border-emerald-400 hover:bg-emerald-50 hover:text-emerald-900"
            >
              {chip}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
