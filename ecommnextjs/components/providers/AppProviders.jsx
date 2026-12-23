"use client";

import { AuthProvider } from "@/context/AuthContext";
import { ToastProvider } from "@/components/providers/ToastProvider";
import { ChatProvider } from "@/components/ai/ChatContext";
import { StorefrontProvider } from "@/context/StorefrontContext";
import MiniCartDrawer from "@/components/cart/MiniCartDrawer";
import ChatWidget from "@/components/ai/ChatWidget";

export default function AppProviders({ children }) {
  return (
    <AuthProvider>
      <ToastProvider>
        <ChatProvider>
          <StorefrontProvider>
            {children}
            <MiniCartDrawer />
            <ChatWidget />
          </StorefrontProvider>
        </ChatProvider>
      </ToastProvider>
    </AuthProvider>
  );
}
