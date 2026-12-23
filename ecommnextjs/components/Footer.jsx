import Link from "next/link";
import { Mail, ShieldCheck, Truck } from "lucide-react";

export default function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid gap-10 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-3">
            <Link href="/" className="flex items-center gap-2.5 text-lg font-black tracking-tight text-slate-950">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-950 text-sm font-black text-emerald-400">
                N
              </span>
              NexCart
            </Link>
            <p className="text-sm leading-6 text-slate-500">
              Curated everyday tech, workspace ergonomics, audio, smart home, and travel essentials delivered across India.
            </p>
            <div className="flex flex-wrap gap-3 pt-1 text-xs font-medium text-slate-600">
              <span className="inline-flex items-center gap-1">
                <Truck className="h-3.5 w-3.5 text-emerald-600" /> Free over ₹999
              </span>
              <span className="inline-flex items-center gap-1">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" /> Secure Checkout
              </span>
            </div>
          </div>

          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900">Shop</h3>
            <ul className="mt-3 space-y-2 text-sm text-slate-600">
              <li><Link href="/product?category=Audio" className="hover:text-slate-950">Audio & Sound</Link></li>
              <li><Link href="/product?category=Workspaces" className="hover:text-slate-950">Workspaces & Desks</Link></li>
              <li><Link href="/product?category=Electronics" className="hover:text-slate-950">Electronics</Link></li>
              <li><Link href="/product?category=Fitness+%26+Outdoors" className="hover:text-slate-950">Fitness & Outdoors</Link></li>
              <li><Link href="/product?category=Smart+Home" className="hover:text-slate-950">Smart Home</Link></li>
              <li><Link href="/product?category=Kitchen" className="hover:text-slate-950">Kitchen</Link></li>
              <li><Link href="/product?category=Fragrances" className="hover:text-slate-950">Fragrances</Link></li>
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900">Customer Care</h3>
            <ul className="mt-3 space-y-2 text-sm text-slate-600">
              <li><Link href="/assistant" className="hover:text-slate-950">Shopping Assistant</Link></li>
              <li><Link href="/user/order" className="hover:text-slate-950">Track an Order</Link></li>
              <li><Link href="/cart" className="hover:text-slate-950">Your Bag</Link></li>
              <li><Link href="/user/dashboard" className="hover:text-slate-950">Account Overview</Link></li>
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900">Support</h3>
            <p className="mt-3 text-sm leading-6 text-slate-500">
              Questions about warranty, returns, sizing, or finding a setup under your budget? Ask our assistant anytime.
            </p>
            <div className="mt-3 inline-flex items-center gap-2 text-sm font-medium text-slate-700">
              <Mail className="h-4 w-4 text-emerald-600" />
              <span>support@nexcart.ai</span>
            </div>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-center justify-between gap-2 border-t border-slate-100 pt-6 text-xs text-slate-400 sm:flex-row">
          <p>© 2026 NexCart. All rights reserved.</p>
          <p>Fast dispatch · 14-day easy returns · 1–3 year brand warranty</p>
        </div>
      </div>
    </footer>
  );
}
