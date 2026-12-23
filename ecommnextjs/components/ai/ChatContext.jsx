"use client";

import { createContext, useCallback, useContext, useState } from "react";

const ChatContext = createContext(null);

export function ChatProvider({ children }) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [pendingPrompt, setPendingPrompt] = useState(null);
  const [contextSlug, setContextSlug] = useState(null);
  const [cartVersion, setCartVersion] = useState(0);

  const openAssistant = useCallback((options = {}) => {
    if (options.productSlug !== undefined) {
      setContextSlug(options.productSlug || null);
    }
    if (options.prompt) {
      setPendingPrompt({ text: options.prompt, id: Date.now() });
    }
    setDrawerOpen(true);
  }, []);

  const closeAssistant = useCallback(() => setDrawerOpen(false), []);
  const toggleAssistant = useCallback(() => setDrawerOpen((v) => !v), []);
  const clearPendingPrompt = useCallback(() => setPendingPrompt(null), []);
  const notifyCartUpdated = useCallback(() => setCartVersion((v) => v + 1), []);

  return (
    <ChatContext.Provider
      value={{
        drawerOpen,
        setDrawerOpen,
        openAssistant,
        closeAssistant,
        toggleAssistant,
        pendingPrompt,
        clearPendingPrompt,
        contextSlug,
        setContextSlug,
        cartVersion,
        notifyCartUpdated,
      }}
    >
      {children}
    </ChatContext.Provider>
  );
}

export function useChatUI() {
  const ctx = useContext(ChatContext);
  if (!ctx) {
    throw new Error("useChatUI must be used inside ChatProvider");
  }
  return ctx;
}
