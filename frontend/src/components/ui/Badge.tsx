import type { ReactNode } from "react";
import { roleBadgeClasses, roleBadgeSidebarClasses, type UserRole } from "../../design/tokens";

type BadgeVariant = "success" | "warning" | "error" | "info" | "neutral";
type BadgeSurface = "light" | "dark";

type BadgeProps = {
  children: ReactNode;
  variant?: BadgeVariant;
  role?: UserRole;
  surface?: BadgeSurface;
  className?: string;
};

const variantClasses: Record<BadgeVariant, string> = {
  success: "bg-[#34c759]/15 text-[#248a3d]",
  warning: "bg-[#ff9f0a]/18 text-[#9a6700]",
  error: "bg-[#ff3b30]/15 text-[#d70015]",
  info: "bg-[#007aff]/12 text-[#007aff]",
  neutral: "bg-[#e8e8ed] text-[#6e6e73]"
};

export default function Badge({ children, variant = "neutral", role, surface = "light", className = "" }: BadgeProps) {
  const tone = role
    ? surface === "dark"
      ? roleBadgeSidebarClasses[role]
      : roleBadgeClasses[role]
    : variantClasses[variant];

  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[12px] font-medium ${tone} ${className}`}
    >
      {children}
    </span>
  );
}
