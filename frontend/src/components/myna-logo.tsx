import { cn } from "@/lib/utils";

export function MynaLogo({
  className,
  size = 32,
  variant = "light",
}: {
  className?: string;
  size?: number;
  variant?: "light" | "dark";
}) {
  const isDark = variant === "dark";
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn("shrink-0", className)}
      aria-label="Shruti Indian Myna emblem"
    >
      {!isDark && (
        <circle
          cx="20"
          cy="20"
          r="18.5"
          fill="#FFFDFA"
          stroke="#D8CEC0"
          strokeWidth="1.2"
        />
      )}
      {/* Subtle acoustic arc */}
      <path
        d="M27.5 11.5C30.2 13.7 31.8 16.9 31.8 20.5"
        stroke="#E4B343"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeOpacity={isDark ? 0.75 : 0.9}
      />
      {/* Stylized Myna body */}
      <path
        d="M11.5 27.5C12.2 21.8 15.2 16.8 19.8 14.8C21.6 14.0 23.4 14.3 24.4 15.6C25.3 16.8 25.0 18.7 23.8 19.8C22.4 21.1 21.4 23.0 21.1 25.2C20.9 26.8 19.5 28.2 17.6 28.5L11.5 27.5Z"
        fill={isDark ? "#F5F0E7" : "#986443"}
      />
      {/* Myna head */}
      <circle cx="21.4" cy="16.7" r="3.8" fill={isDark ? "#E8E0D2" : "#292923"} />
      {/* Golden-yellow eye patch */}
      <ellipse cx="22.3" cy="16.4" rx="1.6" ry="1.25" fill="#E4B343" />
      <circle cx="22.4" cy="16.4" r="0.65" fill="#201F1B" />
      {/* Golden beak */}
      <path d="M24.8 16.2L28.6 17.2L24.9 18.2Z" fill="#E4B343" />
      {/* Wing highlight */}
      <path
        d="M14.2 24.6C15.5 22.0 17.7 20.4 20.0 20.2"
        stroke={isDark ? "#201F1B" : "#F5F0E7"}
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </svg>
  );
}
