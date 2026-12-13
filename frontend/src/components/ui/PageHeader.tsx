import type { ReactNode } from "react";

type PageHeaderProps = {
  title: string;
  subtitle?: ReactNode;
  action?: ReactNode;
  className?: string;
};

export default function PageHeader({ title, subtitle, action, className = "" }: PageHeaderProps) {
  return (
    <header
      className={`mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between ${className}`}
    >
      <div className="min-w-0">
        <h1 className="text-[28px] font-semibold tracking-tight text-[#1d1d1f] sm:text-[32px]">{title}</h1>
        {subtitle ? <p className="mt-1 max-w-2xl text-[15px] leading-snug text-[#6e6e73]">{subtitle}</p> : null}
      </div>
      {action ? <div className="flex shrink-0 flex-wrap items-center gap-2">{action}</div> : null}
    </header>
  );
}
