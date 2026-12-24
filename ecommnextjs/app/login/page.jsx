"use client";

import Link from "next/link";
import { useState } from "react";
import { UserCheck } from "lucide-react";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import FormField, { inputClasses } from "@/components/ui/FormField";
import { useToast } from "@/components/providers/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { getErrorMessage } from "@/lib/utils";

const LoginPage = () => {
  const { login, demoLogin } = useAuth();
  const toast = useToast();
  const [form, setForm] = useState({ email: "", password: "" });
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      await login(form);
      toast.success("Welcome back", "You are signed in.");
    } catch (error) {
      toast.error("Login failed", getErrorMessage(error, "Check your email and password."));
    } finally {
      setLoading(false);
    }
  };

  const handleDemoLogin = async () => {
    setDemoLoading(true);
    try {
      await demoLogin();
      toast.success("Demo account active", "Explore cart, saved address, and sample orders.");
    } catch (error) {
      toast.error("Demo sign-in unavailable", getErrorMessage(error, "Please try again shortly."));
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <div className="mx-auto grid min-h-[calc(100vh-8rem)] max-w-7xl place-items-center px-4 py-12 sm:px-6 lg:px-8">
      <Card className="w-full max-w-md">
        <CardContent className="p-6 sm:p-8">
          <div className="mb-6">
            <p className="text-sm font-semibold uppercase tracking-wide text-emerald-600">Secure access</p>
            <h1 className="mt-2 text-3xl font-black tracking-tight text-slate-950">Sign in</h1>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              Continue shopping, review orders, or operate the admin workspace.
            </p>
          </div>
          <form onSubmit={handleSubmit} className="space-y-4">
            <FormField id="email" label="Email">
              <input
                id="email"
                type="email"
                name="email"
                value={form.email}
                onChange={(e) => setForm((current) => ({ ...current, email: e.target.value }))}
                className={inputClasses()}
                autoComplete="email"
                required
              />
            </FormField>
            <FormField id="password" label="Password">
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  name="password"
                  value={form.password}
                  onChange={(e) => setForm((current) => ({ ...current, password: e.target.value }))}
                  className={inputClasses("pr-20")}
                  autoComplete="current-password"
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
            <div className="flex items-center justify-between text-sm">
              <Link href="/forgot-password" className="font-semibold text-slate-900 hover:underline">
                Forgot password?
              </Link>
              <Link href="/register" className="font-semibold text-slate-900 hover:underline">
                Create account
              </Link>
            </div>
            <Button type="submit" className="w-full" disabled={loading || demoLoading}>
              {loading ? "Signing in..." : "Sign in"}
            </Button>
          </form>

          <div className="my-5 flex items-center gap-3">
            <div className="h-px flex-1 bg-slate-200" />
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              or explore instantly
            </span>
            <div className="h-px flex-1 bg-slate-200" />
          </div>

          <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/70 p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-sm font-bold text-slate-950">Demo shopper account</p>
                <p className="mt-1 text-xs leading-5 text-slate-600">
                  Signed in as <span className="font-semibold text-slate-800">demo@nexcart.ai</span> with a saved address, 2 sample orders, cart, and order tracking.
                </p>
              </div>
              <span className="shrink-0 rounded-full bg-emerald-600/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-emerald-700">
                No signup
              </span>
            </div>
            <Button
              type="button"
              variant="accent"
              className="mt-3.5 w-full"
              disabled={demoLoading || loading}
              onClick={handleDemoLogin}
            >
              <UserCheck className="h-4 w-4" />
              {demoLoading ? "Starting demo session..." : "Continue with Demo Account"}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};

export default LoginPage;
