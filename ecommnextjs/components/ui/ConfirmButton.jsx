"use client";

import { useState } from "react";
import Button from "@/components/ui/Button";

export default function ConfirmButton({
  confirmTitle = "Are you sure?",
  confirmDescription,
  onConfirm,
  children,
  variant = "danger",
  size = "sm",
  className,
  disabled,
}) {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleConfirm = async () => {
    setLoading(true);
    try {
      await onConfirm();
      setOpen(false);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <Button
        type="button"
        variant={variant}
        size={size}
        className={className}
        disabled={disabled}
        onClick={() => setOpen(true)}
      >
        {children}
      </Button>
      {open && (
        <div
          className="fixed inset-0 z-[90] flex items-center justify-center bg-slate-950/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="confirm-title"
        >
          <div className="w-full max-w-md rounded-lg bg-white p-5 shadow-2xl">
            <h2 id="confirm-title" className="text-lg font-semibold text-slate-950">
              {confirmTitle}
            </h2>
            {confirmDescription && (
              <p className="mt-2 text-sm leading-6 text-slate-600">{confirmDescription}</p>
            )}
            <div className="mt-6 flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setOpen(false)} disabled={loading}>
                Cancel
              </Button>
              <Button type="button" variant="danger" onClick={handleConfirm} disabled={loading}>
                {loading ? "Working..." : "Confirm"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
