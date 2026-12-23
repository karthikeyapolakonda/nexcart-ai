"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { cn } from "@/lib/utils";

const ToastContext = createContext(null);

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const dismiss = useCallback((id) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const notify = useCallback(
    ({ title, description, type = "info", duration = 4200 }) => {
      const id = `${Date.now()}-${Math.random()}`;
      setToasts((current) => [...current, { id, title, description, type }]);
      if (duration > 0) {
        window.setTimeout(() => dismiss(id), duration);
      }
      return id;
    },
    [dismiss]
  );

  const value = useMemo(
    () => ({
      notify,
      success: (title, description) => notify({ title, description, type: "success" }),
      error: (title, description) => notify({ title, description, type: "error", duration: 6000 }),
      info: (title, description) => notify({ title, description, type: "info" }),
      dismiss,
    }),
    [dismiss, notify]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed right-4 top-20 z-[100] flex w-[calc(100vw-2rem)] max-w-sm flex-col gap-3">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role="status"
            className={cn(
              "rounded-lg border bg-white p-4 shadow-xl shadow-slate-900/10 transition",
              toast.type === "success" && "border-emerald-200",
              toast.type === "error" && "border-red-200",
              toast.type === "info" && "border-slate-200"
            )}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p
                  className={cn(
                    "text-sm font-semibold",
                    toast.type === "success" && "text-emerald-800",
                    toast.type === "error" && "text-red-800",
                    toast.type === "info" && "text-slate-900"
                  )}
                >
                  {toast.title}
                </p>
                {toast.description && (
                  <p className="mt-1 text-sm leading-5 text-slate-600">{toast.description}</p>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismiss(toast.id)}
                className="rounded-md px-2 py-1 text-sm text-slate-500 hover:bg-slate-100 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-400"
                aria-label="Dismiss notification"
              >
                x
              </button>
            </div>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error("useToast must be used inside ToastProvider");
  }
  return context;
}
