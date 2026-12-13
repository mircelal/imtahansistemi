import type { ReactNode } from "react";

type EmptyStateProps = {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
};

export default function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-[20px] bg-white px-6 py-12 text-center shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      {icon ? <div className="mb-4 text-[#8e8e93]">{icon}</div> : null}
      <h3 className="text-[17px] font-semibold text-[#1d1d1f]">{title}</h3>
      {description ? <p className="mt-1 max-w-sm text-[15px] leading-snug text-[#6e6e73]">{description}</p> : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}
