"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import FormField, { inputClasses } from "@/components/ui/FormField";
import { useToast } from "@/components/providers/ToastProvider";
import { accountService } from "@/lib/services";
import { getErrorMessage } from "@/lib/utils";

export default function ResetPasswordPage() {
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [complete, setComplete] = useState(false);
  const [loading, setLoading] = useState(false);
  const toast = useToast();

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    setToken(query.get("token") || "");
  }, []);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    try {
      await accountService.resetPassword(token, password);
      setComplete(true);
      toast.success("Password updated", "You can sign in with the new password.");
    } catch (error) {
      toast.error("Could not reset password", getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto grid min-h-[calc(100vh-8rem)] max-w-7xl place-items-center px-4 py-12 sm:px-6 lg:px-8">
      <Card className="w-full max-w-md">
        <CardContent className="p-6 sm:p-8">
          <h1 className="text-3xl font-black tracking-tight text-slate-950">Choose a new password</h1>
          {!token ? (
            <div className="mt-5 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
              This reset link is missing a token. Request a fresh reset email.
            </div>
          ) : complete ? (
            <div className="mt-5 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
              Your password has been updated.
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <FormField id="new-password" label="New password" hint="Use at least 8 characters with upper/lowercase and a digit.">
                <div className="relative">
                  <input
                    id="new-password"
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    className={inputClasses("pr-20")}
                    minLength={8}
                    required
                  />
                  <button
                    type="button"
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-2 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-100"
                    onClick={() => setShowPassword((value) => !value)}
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              </FormField>
              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Updating..." : "Update password"}
              </Button>
            </form>
          )}
          <div className="mt-5 flex justify-center gap-2">
            <Button href="/forgot-password" variant="secondary">Request reset</Button>
            <Button href="/login">Sign in</Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
