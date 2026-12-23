"use client";

import Link from "next/link";
import { useState } from "react";
import Button from "@/components/ui/Button";
import Card, { CardContent } from "@/components/ui/Card";
import FormField, { inputClasses } from "@/components/ui/FormField";
import { useToast } from "@/components/providers/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { getErrorMessage } from "@/lib/utils";

const LoginPage = () => {
  const { login } = useAuth();
  const toast = useToast();
  const [form, setForm] = useState({ email: "", password: "" });
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);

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
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Signing in..." : "Sign in"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
};

export default LoginPage;
