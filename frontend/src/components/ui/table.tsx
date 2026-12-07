import * as React from "react";

import { cn } from "@/lib/utils";

// The wide table scrolls sideways inside its container, so the container takes focus (a keyboard user can scroll it
// with the arrow keys); with a `label` it is also a named region. An `aria-label` is taken as the label: on the
// <table> itself it would leave the focusable container without a name.
function Table({ className, label, "aria-label": ariaLabel, ...props }: React.ComponentProps<"table"> & { label?: string }) {
  label = label ?? ariaLabel;
  return (
    <div
      tabIndex={0}
      {...(label ? { role: "region", "aria-label": label } : {})}
      className="relative w-full overflow-x-auto rounded-lg border focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
    >
      <table data-slot="table" className={cn("w-full caption-bottom text-sm [overflow-wrap:normal] [word-break:normal]", className)} {...props} />
    </div>
  );
}
function TableHeader(props: React.ComponentProps<"thead">) {
  return <thead className="bg-muted/50 [&_tr]:border-b [&_tr]:hover:bg-transparent" {...props} />;
}
function TableBody(props: React.ComponentProps<"tbody">) {
  return <tbody className="[&_tr:last-child]:border-0" {...props} />;
}
function TableRow({ className, ...props }: React.ComponentProps<"tr">) {
  return <tr className={cn("border-b transition-colors hover:bg-muted/40", className)} {...props} />;
}
function TableHead({ className, ...props }: React.ComponentProps<"th">) {
  return <th className={cn("h-9 px-3 text-left align-middle text-xs font-medium whitespace-nowrap text-muted-foreground", className)} {...props} />;
}
function TableCell({ className, ...props }: React.ComponentProps<"td">) {
  return <td className={cn("px-3 py-2.5 align-middle", className)} {...props} />;
}

export { Table, TableBody, TableCell, TableHead, TableHeader, TableRow };
