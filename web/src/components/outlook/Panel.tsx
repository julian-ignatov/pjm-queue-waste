import type { ReactNode } from "react";

export function OutlookPanel({
  step,
  title,
  question,
  children,
}: {
  step: string;
  title: string;
  question: string;
  children: ReactNode;
}) {
  return (
    <section className="flex min-w-0 flex-col gap-4 rounded-xl border border-line p-5">
      <div>
        <p className="font-mono text-[11px] tracking-widest text-muted uppercase">{step}</p>
        <h3 className="mt-1 text-lg font-semibold leading-snug">{title}</h3>
        <p className="mt-0.5 text-sm text-muted">{question}</p>
      </div>
      {children}
    </section>
  );
}

export function PanelSection({
  title,
  tag,
  children,
}: {
  title: string;
  tag?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="border-t border-line pt-3.5">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-xs font-semibold tracking-wider text-muted uppercase">{title}</h4>
        {tag}
      </div>
      {children}
    </div>
  );
}

export function Note({ children }: { children: ReactNode }) {
  return <p className="mt-2 text-xs text-muted">{children}</p>;
}
