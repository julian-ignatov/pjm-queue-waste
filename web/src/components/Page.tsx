import type { ReactNode } from "react";

export function PageHeader({
  title,
  description,
  placeholder,
}: {
  title: string;
  description: string;
  placeholder: boolean;
}) {
  return (
    <div className="mb-6">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-2xl font-semibold">{title}</h2>
        {placeholder && (
          <span className="rounded-full border border-warn bg-warn-bg px-2.5 py-0.5 text-xs font-medium text-warn">
            Placeholder data
          </span>
        )}
      </div>
      <p className="mt-1 text-muted">{description}</p>
    </div>
  );
}

export function Card({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <section className="rounded-lg border border-line p-4">
      <h3 className="text-sm font-medium text-muted">{title}</h3>
      <div className="mt-3 min-h-20">{children}</div>
    </section>
  );
}
