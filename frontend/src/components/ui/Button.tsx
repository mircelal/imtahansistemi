import type { ButtonHTMLAttributes, ReactNode } from "react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
type ButtonSize = "sm" | "md" | "lg";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  children: ReactNode;
};

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    "bg-[#007aff] text-white hover:bg-[#0066d6] active:scale-[0.98] disabled:opacity-40",
  secondary:
    "bg-[#e8e8ed] text-[#1d1d1f] hover:bg-[#dcdcde] active:scale-[0.98] disabled:opacity-40",
  ghost: "bg-transparent text-[#007aff] hover:bg-[#007aff]/10 active:scale-[0.98] disabled:opacity-40",
  danger:
    "bg-[#ff3b30] text-white hover:bg-[#d70015] active:scale-[0.98] disabled:opacity-40"
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "min-h-9 rounded-[10px] px-3 text-[13px] font-semibold",
  md: "min-h-11 rounded-[12px] px-4 text-[15px] font-semibold",
  lg: "min-h-12 rounded-[14px] px-5 text-[17px] font-semibold"
};

export default function Button({
  variant = "primary",
  size = "md",
  className = "",
  children,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-2 transition ${variantClasses[variant]} ${sizeClasses[size]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
