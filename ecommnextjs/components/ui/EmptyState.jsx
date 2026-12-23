import Button from "@/components/ui/Button";

export default function EmptyState({ title, description, actionHref, actionLabel, action }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white px-6 py-10 text-center">
      <p className="text-base font-semibold text-slate-900">{title}</p>
      {description && <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-600">{description}</p>}
      {actionHref && actionLabel && (
        <Button href={actionHref} className="mt-5">
          {actionLabel}
        </Button>
      )}
      {action}
    </div>
  );
}
