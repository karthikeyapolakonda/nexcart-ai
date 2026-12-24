"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, MessageCircle, RotateCcw, ShieldCheck, Truck, UserCheck, Zap } from "lucide-react";
import { useChatUI } from "@/components/ai/ChatContext";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/providers/ToastProvider";
import { getErrorMessage } from "@/lib/utils";

const TRUST_ITEMS = [
  {
    icon: Truck,
    title: "Free Express Shipping",
    desc: "On all orders above ₹999",
  },
  {
    icon: RotateCcw,
    title: "14-Day Easy Returns",
    desc: "Doorstep pickup & fast refunds",
  },
  {
    icon: ShieldCheck,
    title: "1–3 Year Warranty",
    desc: "Direct brand replacement cover",
  },
  {
    icon: Zap,
    title: "24h Dispatch",
    desc: "Same/next-day fulfillment",
  },
];

export default function Hero() {
  const { openAssistant } = useChatUI();
  const { user, loading: authLoading, demoLogin } = useAuth();
  const toast = useToast();
  const [demoLoading, setDemoLoading] = useState(false);

  const handleDemoLogin = async () => {
    setDemoLoading(true);
    try {
      await demoLogin({ redirectTo: "/user/dashboard" });
      toast.success("Demo account active", "Explore saved address, sample orders, and checkout.");
    } catch (error) {
      toast.error("Demo sign-in unavailable", getErrorMessage(error, "Please try signing in manually."));
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <section>
      <div className="relative overflow-hidden bg-slate-950 text-white">
        <img
          src="/hero-banner.webp"
          alt="NexCart modern workspace and audio collection"
          className="absolute inset-0 h-full w-full object-cover object-center opacity-75"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-slate-950/95 via-slate-950/75 to-slate-950/20" />
        <div className="absolute inset-0 bg-gradient-to-t from-slate-950/60 via-transparent to-transparent" />

        <div className="relative mx-auto flex min-h-[480px] max-w-7xl items-center px-4 py-20 sm:px-6 lg:min-h-[540px] lg:px-8">
          <div className="max-w-2xl animate-float-in">
            <span className="inline-flex items-center gap-2 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3.5 py-1 text-xs font-semibold text-emerald-300 backdrop-blur">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              2026 Collection · 66 Curated Essentials
            </span>

            <h1 className="mt-5 text-4xl font-black leading-[1.06] tracking-tight sm:text-6xl">
              Everyday tech,
              <br />
              designed to last.
            </h1>

            <p className="mt-5 max-w-lg text-base leading-7 text-slate-200/95 sm:text-lg">
              Thoughtfully engineered audio, ergonomic desks, smart home gear,
              and travel essentials — backed by instant personal shopping help.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link
                href="/product"
                className="inline-flex h-12 items-center justify-center gap-2 rounded-full bg-emerald-600 px-6 text-sm font-semibold text-white shadow-lg shadow-emerald-950/30 transition hover:bg-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-400 focus:ring-offset-2 focus:ring-offset-slate-950"
              >
                Explore Collection
                <ArrowRight className="h-4 w-4" />
              </Link>
              <button
                type="button"
                onClick={() => openAssistant()}
                className="inline-flex h-12 items-center justify-center gap-2 rounded-full border border-white/20 bg-white/10 px-6 text-sm font-semibold text-white backdrop-blur transition hover:bg-white/20 focus:outline-none focus:ring-2 focus:ring-white/40 focus:ring-offset-2 focus:ring-offset-slate-950"
              >
                <MessageCircle className="h-4 w-4 text-emerald-300" />
                Ask Assistant
              </button>
              {!authLoading && (
                user ? (
                  <Link
                    href={user.is_admin ? "/admin/dashboard" : "/user/dashboard"}
                    className="inline-flex h-12 items-center justify-center gap-2 rounded-full border border-emerald-400/40 bg-emerald-500/15 px-6 text-sm font-semibold text-emerald-100 backdrop-blur transition hover:border-emerald-300/60 hover:bg-emerald-500/25 hover:text-white focus:outline-none focus:ring-2 focus:ring-emerald-400 focus:ring-offset-2 focus:ring-offset-slate-950"
                  >
                    <UserCheck className="h-4 w-4 text-emerald-300" />
                    {user.is_admin ? "Admin Console" : "My Dashboard"}
                  </Link>
                ) : (
                  <button
                    type="button"
                    disabled={demoLoading}
                    onClick={handleDemoLogin}
                    className="inline-flex h-12 items-center justify-center gap-2 rounded-full border border-emerald-400/40 bg-emerald-500/15 px-6 text-sm font-semibold text-emerald-100 backdrop-blur transition hover:border-emerald-300/60 hover:bg-emerald-500/25 hover:text-white focus:outline-none focus:ring-2 focus:ring-emerald-400 focus:ring-offset-2 focus:ring-offset-slate-950 disabled:opacity-60"
                  >
                    <UserCheck className="h-4 w-4 text-emerald-300" />
                    {demoLoading ? "Starting demo..." : "Try Demo Account"}
                  </button>
                )
              )}
            </div>

            {!authLoading && (
              <p className="mt-4 text-xs text-slate-300/90">
                {user ? (
                  <>
                    Signed in as <strong className="font-semibold text-white">{user.email}</strong>
                  </>
                ) : (
                  "One-click shopper demo · Includes saved address & 2 sample orders · No signup needed"
                )}
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Storefront Trust Strip */}
      <div className="border-b border-slate-200 bg-white">
        <div className="mx-auto grid max-w-7xl grid-cols-2 gap-4 px-4 py-5 sm:px-6 lg:grid-cols-4 lg:gap-8 lg:px-8">
          {TRUST_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.title} className="flex items-center gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-800">
                  <Icon className="h-5 w-5" />
                </div>
                <div className="min-w-0">
                  <p className="truncate text-sm font-bold text-slate-950">{item.title}</p>
                  <p className="truncate text-xs text-slate-500">{item.desc}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
