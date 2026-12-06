import { BookOpen, HeartPulse, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

import { BrandMark } from "@/components/shell/Sidebar";
import { LanguageSwitch, useI18n } from "@/i18n";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

/** The pages outside the app shell (log in, join). From tablet width a brand panel sits on the left (Y5, v7 plan):
 *  what the product is and three privacy points, in the words of the privacy notice. On a phone the panel is left out, so
 *  the form stays on the first screen. The page h1 is the title above the card, as before. */
export default function AuthLayout({ title, titleId, description, language = true, below, children }: {
  title: string; titleId: string; description?: ReactNode; language?: boolean; below?: ReactNode; children: ReactNode;
}) {
  useDocumentTitle(title);
  return (
    <div className="flex min-h-dvh">
      <BrandPanel />
      <main className="relative flex min-h-dvh flex-1 flex-col items-center justify-center bg-sidebar px-4 py-16">
        {language && <div className="absolute top-4 right-4"><LanguageSwitch /></div>}
        <div className="w-full max-w-sm space-y-6">
          <div className="flex flex-col items-center gap-3 text-center">
            <BrandMark className="size-12 rounded-xl" />
            <div className="space-y-1">
              <h1 id={titleId} className="text-2xl font-bold tracking-tight">{title}</h1>
              {description && <p className="text-sm text-muted-foreground">{description}</p>}
            </div>
          </div>
          <div className="rounded-2xl border bg-card p-7 text-card-foreground shadow-float">{children}</div>
          {below}
        </div>
      </main>
    </div>
  );
}

function BrandPanel() {
  const { t } = useI18n();
  const points = [
    { icon: BookOpen, text: t("auth.pointSources") },
    { icon: ShieldCheck, text: t("auth.pointPrivacy") },
    { icon: HeartPulse, text: t("auth.pointHealth") },
  ];
  return (
    <aside aria-label={t("app.name")}
           className="relative hidden w-[44%] max-w-xl shrink-0 flex-col gap-10 overflow-hidden bg-[oklch(0.33_0.05_210)] px-12 py-14 text-white md:flex">
      {/* rings in the corner: decoration only */}
      <svg aria-hidden viewBox="0 0 600 600" className="pointer-events-none absolute -right-52 -bottom-52 size-[26rem] opacity-15 xl:-right-40 xl:-bottom-40 xl:size-[34rem]">
        {[290, 220, 150].map((r) => <circle key={r} cx="300" cy="300" r={r} fill="none" stroke="currentColor" strokeWidth="2" className="text-tint-teal" />)}
        <circle cx="300" cy="300" r="80" fill="none" stroke="currentColor" strokeWidth="2" className="text-brand-amber" />
      </svg>
      <div className="flex items-center gap-3">
        <BrandMark className="size-10 rounded-xl" />
        <span className="text-xl font-bold tracking-tight">{t("app.name")}</span>
      </div>
      <div className="relative space-y-4">
        <p className="text-4xl leading-tight font-bold tracking-tight text-balance">{t("auth.heroTitle")}</p>
        <p className="text-lg leading-relaxed text-white/80">{t("auth.heroLead")}</p>
      </div>
      <ul className="relative space-y-4">
        {points.map(({ icon: Icon, text }) => (
          <li key={text} className="flex items-start gap-3">
            <span aria-hidden className="flex size-9 shrink-0 items-center justify-center rounded-full bg-white/10 text-tint-teal">
              <Icon className="size-4.5" />
            </span>
            <span className="pt-1.5 text-[0.9375rem] leading-snug text-white/90">{text}</span>
          </li>
        ))}
      </ul>
    </aside>
  );
}
