import { ProductGridSkeleton } from "@/components/ui/Skeleton";

export default function Loading() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="mb-8 h-8 w-64 animate-pulse rounded bg-slate-200" />
      <ProductGridSkeleton count={6} />
    </div>
  );
}
