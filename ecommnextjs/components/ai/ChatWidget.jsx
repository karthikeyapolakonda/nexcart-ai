"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Maximize2,
  MessageCircle,
  RotateCcw,
  Send,
  Sparkles,
  Square,
  X,
} from "lucide-react";
import { useChatUI } from "@/components/ai/ChatContext";
import ChatMessageContent from "@/components/ai/ChatMessageContent";
import { getGuestSessionId, streamChatMessage } from "@/lib/ai";
import { cn } from "@/lib/utils";

const DEFAULT_PROMPTS = [
  "Best wireless headphones for flights",
  "Build a WFH setup under ₹15,000",
  "What's your return & refund policy?",
  "Compare mechanical keyboard vs mouse",
];

export default function ChatWidget() {
  const pathname = usePathname();
  const {
    drawerOpen,
    openAssistant,
    closeAssistant,
    pendingPrompt,
    clearPendingPrompt,
    contextSlug,
    setContextSlug,
    notifyCartUpdated,
  } = useChatUI();

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState(null);
  const [streaming, setStreaming] = useState(false);
  const [guestId, setGuestId] = useState(null);
  const abortRef = useRef(null);
  const scrollRef = useRef(null);

  useEffect(() => {
    setGuestId(getGuestSessionId());
  }, []);

  useEffect(() => {
    const match = pathname?.match(/^\/product\/([^/]+)$/);
    setContextSlug(match ? decodeURIComponent(match[1]) : null);
  }, [pathname, setContextSlug]);

  // Only scroll the internal message pane when the widget is actually open
  useEffect(() => {
    if (!drawerOpen || messages.length === 0) return;
    const el = scrollRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, drawerOpen]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape" && drawerOpen) closeAssistant();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen, closeAssistant]);

  const sendMessage = useCallback(
    async (rawText) => {
      const text = (rawText || "").trim();
      if (!text || streaming) return;

      const userTempId = `temp-user-${Date.now()}`;
      const botTempId = `temp-bot-${Date.now() + 1}`;
      setInput("");
      setStreaming(true);

      setMessages((prev) => [
        ...prev,
        { id: userTempId, role: "user", content: text },
        {
          id: botTempId,
          role: "assistant",
          content: "",
          isStreaming: true,
          tool_calls: [],
          citations: [],
          cards: {},
        },
      ]);

      const controller = new AbortController();
      abortRef.current = controller;

      try {
        await streamChatMessage({
          message: text,
          conversationId,
          guestSessionId: guestId || getGuestSessionId(),
          currentProductSlug: contextSlug,
          signal: controller.signal,
          onEvent: (eventType, data) => {
            if (eventType === "meta") {
              if (data.conversation_id) setConversationId(data.conversation_id);
              if (data.guardrail_triggered) {
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === botTempId ? { ...m, guardrail_triggered: true } : m
                  )
                );
              }
            } else if (eventType === "tool_start") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === botTempId
                    ? {
                        ...m,
                        tool_calls: [
                          ...(m.tool_calls || []),
                          { tool: data.tool, status: "running" },
                        ],
                      }
                    : m
                )
              );
            } else if (eventType === "tool_result") {
              setMessages((prev) =>
                prev.map((m) => {
                  if (m.id !== botTempId) return m;
                  const updated = [...(m.tool_calls || [])];
                  const idx = updated.findIndex(
                    (t) => t.tool === data.tool && t.status === "running"
                  );
                  if (idx >= 0) updated[idx] = { ...data, status: "done" };
                  else updated.push({ ...data, status: "done" });
                  return { ...m, tool_calls: updated };
                })
              );
            } else if (eventType === "cards") {
              if (data.cart_updated) notifyCartUpdated();
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === botTempId
                    ? {
                        ...m,
                        cards: {
                          products: data.products || [],
                          comparison: data.comparison || [],
                          bundle: data.bundle || null,
                          orders: data.orders || [],
                          cart: data.cart || null,
                        },
                        citations: data.citations || [],
                      }
                    : m
                )
              );
            } else if (eventType === "delta") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === botTempId
                    ? { ...m, content: (m.content || "") + (data.text || "") }
                    : m
                )
              );
            } else if (eventType === "done") {
              if (data.cart_updated) notifyCartUpdated();
              if (data.conversation_id) setConversationId(data.conversation_id);
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === botTempId
                    ? {
                        ...m,
                        id: data.message_id || botTempId,
                        isStreaming: false,
                        grounding_score: data.grounding_score,
                        guardrail_triggered: data.guardrail_triggered,
                        suggested_followups: data.suggested_followups || [],
                        citations: data.citations || m.citations,
                        tool_calls: data.tool_calls || m.tool_calls,
                        cards: data.cards || m.cards,
                      }
                    : m
                )
              );
            }
          },
        });
      } catch (err) {
        if (err.name !== "AbortError") {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === botTempId
                ? {
                    ...m,
                    isStreaming: false,
                    content:
                      m.content ||
                      "Sorry, I couldn't connect right now. Please try again in a moment.",
                  }
                : m
            )
          );
        }
      } finally {
        setStreaming(false);
        abortRef.current = null;
      }
    },
    [streaming, conversationId, guestId, contextSlug, notifyCartUpdated]
  );

  useEffect(() => {
    if (drawerOpen && pendingPrompt?.text && !streaming) {
      const text = pendingPrompt.text;
      clearPendingPrompt();
      sendMessage(text);
    }
  }, [drawerOpen, pendingPrompt, streaming, clearPendingPrompt, sendMessage]);

  if (pathname === "/assistant") return null;

  const resetChat = () => {
    abortRef.current?.abort();
    setStreaming(false);
    setMessages([]);
    setConversationId(null);
  };

  const contextualPrompts = contextSlug
    ? [
        "Compare this with similar alternatives",
        "Is this good for everyday use?",
        "What warranty covers this item?",
        "Add this item to my bag",
      ]
    : DEFAULT_PROMPTS;

  return (
    <>
      {/* Sleek Floating Concierge Button */}
      {!drawerOpen && (
        <button
          type="button"
          onClick={() => openAssistant()}
          aria-label="Open NexCart Assistant"
          className="fixed bottom-5 right-5 z-50 flex items-center gap-2.5 rounded-full bg-slate-950 px-5 py-3 text-sm font-semibold text-white shadow-2xl shadow-slate-950/30 ring-1 ring-white/15 transition duration-200 hover:-translate-y-0.5 hover:bg-emerald-700"
        >
          <span className="relative flex h-2.5 w-2.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
            <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400" />
          </span>
          <MessageCircle className="h-4 w-4" />
          <span>Ask Assistant</span>
        </button>
      )}

      {/* Floating Modern Concierge Window */}
      <div
        className={cn(
          "fixed bottom-0 right-0 z-[90] flex h-[100dvh] w-full flex-col overflow-hidden bg-slate-50 shadow-2xl transition-all duration-300 ease-out sm:bottom-5 sm:right-5 sm:h-[640px] sm:max-h-[calc(100vh-2.5rem)] sm:w-[420px] sm:rounded-3xl sm:border sm:border-slate-200/80",
          drawerOpen
            ? "translate-y-0 scale-100 opacity-100"
            : "pointer-events-none translate-y-6 scale-95 opacity-0"
        )}
        aria-hidden={!drawerOpen}
      >
        {/* Elevated Dark Header */}
        <header className="flex items-center justify-between bg-slate-950 px-4 py-3.5 text-white">
          <div className="flex items-center gap-3">
            <div className="relative flex h-9 w-9 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-400 to-teal-600 text-slate-950 shadow-sm">
              <Sparkles className="h-4 w-4" />
              <span className="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-slate-950 bg-emerald-400" />
            </div>
            <div>
              <h2 className="text-sm font-bold leading-tight">NexCart Assistant</h2>
              <p className="text-[11px] text-slate-300">
                Personal shopping &amp; order help · Online
              </p>
            </div>
          </div>
          <div className="flex items-center gap-0.5">
            <button
              type="button"
              onClick={resetChat}
              title="Start new chat"
              className="rounded-full p-2 text-slate-300 transition hover:bg-white/10 hover:text-white"
            >
              <RotateCcw className="h-4 w-4" />
            </button>
            <Link
              href="/assistant"
              onClick={closeAssistant}
              title="Expand to full screen"
              className="rounded-full p-2 text-slate-300 transition hover:bg-white/10 hover:text-white"
            >
              <Maximize2 className="h-4 w-4" />
            </Link>
            <button
              type="button"
              onClick={closeAssistant}
              title="Close"
              className="rounded-full p-2 text-slate-300 transition hover:bg-white/10 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </header>

        {contextSlug && (
          <div className="flex items-center justify-between border-b border-emerald-200/70 bg-emerald-50 px-4 py-1.5 text-[11px] font-medium text-emerald-900">
            <span className="truncate">Viewing: <strong>{contextSlug.replace(/-/g, " ")}</strong></span>
          </div>
        )}

        {/* Messages */}
        <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-4">
          {messages.length === 0 ? (
            <div className="space-y-4 py-2">
              <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-xs">
                <p className="text-sm font-bold text-slate-950">Hi! How can I help you shop today?</p>
                <p className="mt-1 text-xs leading-5 text-slate-500">
                  Ask me to find products, build a bundle under your budget, compare options, check shipping &amp; returns, or track your orders.
                </p>
              </div>
              <div className="space-y-2">
                <p className="px-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  Quick ideas
                </p>
                {contextualPrompts.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => sendMessage(prompt)}
                    className="flex w-full items-center justify-between rounded-xl border border-slate-200/90 bg-white px-3.5 py-2.5 text-left text-xs font-medium text-slate-800 shadow-xs transition hover:border-emerald-400 hover:bg-emerald-50"
                  >
                    <span>{prompt}</span>
                    <Send className="h-3.5 w-3.5 shrink-0 text-slate-300" />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <ChatMessageContent
                key={msg.id}
                message={msg}
                guestSessionId={guestId}
                onFollowupClick={(q) => sendMessage(q)}
                compact
              />
            ))
          )}
        </div>

        {/* Input Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage(input);
          }}
          className="border-t border-slate-200/80 bg-white p-3"
        >
          <div className="flex items-end gap-2 rounded-2xl border border-slate-200 bg-slate-50 p-1.5 pl-3 focus-within:border-emerald-600 focus-within:bg-white focus-within:ring-2 focus-within:ring-emerald-600/15">
            <textarea
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendMessage(input);
                }
              }}
              placeholder="Ask anything about products or orders..."
              className="max-h-24 min-h-[34px] flex-1 resize-none bg-transparent py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
            />
            {streaming ? (
              <button
                type="button"
                onClick={() => {
                  abortRef.current?.abort();
                  setStreaming(false);
                }}
                aria-label="Stop response"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-rose-600 text-white hover:bg-rose-700"
              >
                <Square className="h-3.5 w-3.5" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                aria-label="Send message"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-slate-950 text-white transition hover:bg-emerald-700 disabled:bg-slate-200 disabled:text-slate-400"
              >
                <Send className="h-4 w-4" />
              </button>
            )}
          </div>
          <p className="mt-1.5 text-center text-[10px] text-slate-400">
            Live catalog prices &amp; stock ·{" "}
            <Link href="/assistant" onClick={closeAssistant} className="font-semibold text-emerald-700 hover:underline">
              Full view
            </Link>
          </p>
        </form>
      </div>
    </>
  );
}
