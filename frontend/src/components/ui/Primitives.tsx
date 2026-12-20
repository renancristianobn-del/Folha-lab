import type { ReactNode } from "react";

type BadgeTone = "forest" | "sage" | "neutral" | "amber" | "danger";

const BADGE_STYLES: Record<BadgeTone, string> = {
  forest: "border-forest-800/20 bg-forest-800 text-white",
  sage: "border-leaf-200 bg-leaf-100 text-forest-900",
  neutral: "border-graphite-200 bg-graphite-50 text-graphite-700",
  amber: "border-amber-200 bg-amber-50 text-amber-900",
  danger: "border-red-200 bg-red-50 text-red-800",
};

export function StatusBadge({
  children,
  tone = "sage",
  className = "",
}: {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${BADGE_STYLES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export function SurfaceCard({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-2xl border border-graphite-200 bg-white shadow-[0_1px_2px_rgba(13,53,40,0.04)] ${className}`}
    >
      {children}
    </div>
  );
}

export function EmptyStateBox({
  icon,
  title,
  description,
  action,
}: {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-graphite-200 bg-graphite-50/70 px-6 py-10 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-leaf-100 text-forest-800">
        {icon}
      </div>
      <h3 className="mt-3 text-sm font-semibold text-forest-950">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-graphite-600">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}
