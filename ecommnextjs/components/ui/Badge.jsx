import { cn, toTitleCase } from "@/lib/utils";

const statusStyles = {
  pending: "bg-amber-50 text-amber-800 ring-amber-200",
  processing: "bg-sky-50 text-sky-800 ring-sky-200",
  confirmed: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  success: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  shipped: "bg-indigo-50 text-indigo-800 ring-indigo-200",
  delivered: "bg-teal-50 text-teal-800 ring-teal-200",
  cancelled: "bg-red-50 text-red-800 ring-red-200",
  failed: "bg-red-50 text-red-800 ring-red-200",
};

export default function Badge({ children, status, className }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset",
        statusStyles[status] || "bg-slate-100 text-slate-700 ring-slate-200",
        className
      )}
    >
      {children || toTitleCase(status)}
    </span>
  );
}
