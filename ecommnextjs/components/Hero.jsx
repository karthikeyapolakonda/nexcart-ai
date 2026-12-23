"use client";

import { ArrowRight, MessageCircle, RotateCcw, ShieldCheck, Truck, Zap } from "lucide-react";
import Button from "@/components/ui/Button";
import { useChatUI } from "@/components/ai/ChatContext";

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
          <div className="max-w-xl animate-float-in">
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

            <div className="mt-8 flex flex-wrap gap-3">
              <Button
                href="/product"
                variant="accent"
                size="lg"
                className="rounded-full px-6 shadow-lg shadow-emerald-950/30"
              >
                Explore Collection
                <ArrowRight className="h-4 w-4" />
              </Button>
              <Button
                type="button"
                variant="secondary"
                size="lg"
                onClick={() => openAssistant()}
                className="rounded-full border-white/20 bg-white/10 px-6 text-white backdrop-blur hover:bg-white/20 hover:text-white"
              >
                <MessageCircle className="h-4 w-4 text-emerald-300" />
                Ask Assistant
              </Button>
            </div>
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
