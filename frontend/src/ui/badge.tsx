// Adapted from Untitled UI React BadgeWithDot (MIT), compact filled variant.
import { cn } from "./cn";
const colors = {
  gray: "bg-muted text-muted-foreground ring-border",
  warning: "bg-amber-50 text-amber-900 ring-amber-200",
  success: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  brand: "bg-red-50 text-primary ring-red-200",
};
export function BadgeWithDot({
  children,
  color = "gray",
}: {
  children: React.ReactNode;
  color?: keyof typeof colors;
}) {
  return (
    <span
      className={cn(
        "inline-flex w-fit items-center whitespace-nowrap rounded-md ring-1 ring-inset gap-1.5 py-0.5 px-2 text-xs font-medium",
        colors[color],
      )}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {children}
    </span>
  );
}
