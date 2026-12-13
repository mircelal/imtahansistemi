import type { ReactNode } from "react";

type CardProps = {
  children: ReactNode;
  className?: string;
  padding?: "none" | "sm" | "md" | "lg";
};

const paddingClasses = {
  none: "",
  sm: "p-4",
  md: "p-6",
  lg: "p-8"
};

export default function Card({ children, className = "", padding = "md" }: CardProps) {
  return (
    <section
      className={`rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)] ${paddingClasses[padding]} ${className}`}
    >
      {children}
    </section>
  );
}
