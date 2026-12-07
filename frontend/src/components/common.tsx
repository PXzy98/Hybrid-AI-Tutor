import { Check, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { ApiError } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/i18n";
import type { MessageKey } from "@/i18n/en";
import { typeWords } from "@/lib/placeholders";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

/** The fixed sentences of the announcement and quiz endpoints in the UI's language (the server sentence is English). The
 *  privacy refusal names the entity types only, never the text. */
function serverSentence(message: string, t: ReturnType<typeof useI18n>["t"]): string | null {
  const found = /^the privacy scan found student data: (.+)$/i.exec(message);
  if (found) return t("error.privacyFound", { types: found[1] });
  const personal = /^remove personal details from the instruction: (.+)$/i.exec(message);
  if (personal) return t("error.instructionPersonal", { types: typeWords(personal[1], t) });
  const fixed: Record<string, MessageKey> = {
    "the title cannot be empty": "error.titleEmpty",
    "the course is archived": "error.courseArchived",
    "announcement not found": "error.announcementGone",
    "options must differ": "error.optionsDiffer",
    "invalid username or password": "error.loginInvalid",
    "too many failed attempts; try again later": "error.loginLocked",
    "this account is deactivated; ask an administrator to reactivate it": "error.accountDisabled",
    "the basic level must end below the start of the advanced level, both between 0 and 1": "error.levelOrder",
    "the level buffer must be between 0 and 0.2": "error.levelBuffer",
    "the intermediate level must be at least twice as wide as the level buffer": "error.levelBand",
    "the invitation code is invalid or expired, or this e-mail is not on the course list": "error.joinRefused",
  };
  const key = fixed[message.toLowerCase()] as MessageKey | undefined;
  return key ? t(key) : null;
}

/** The text of option `j` of a quiz question. True/false options are stored as "True" and "False", so they are
 *  shown in the reader's language. */
export function quizOption(q: { kind?: string; options?: string[] | null }, j: number, t: ReturnType<typeof useI18n>["t"]): string {
  if (q.kind === "true_false" && (j === 0 || j === 1)) return t(j === 0 ? "quiz.true" : "quiz.false");
  return (q.options ?? [])[j] ?? String(j + 1);
}

/** A failed request, shown with the server's English sentence (the codes below get a translated one). */
export function ErrorNote({ error, id }: { error: unknown; id?: string }) {
  const { t } = useI18n();
  if (!error) return null;
  let text = error instanceof Error ? error.message : t("app.serverUnreachable");
  if (error instanceof ApiError) {
    if (error.code === "model_failed") text = t("error.modelFailed");
    if (error.code === "model_busy") text = t("error.modelBusy");
    if (error.code === "usage_limit") text = t("error.usageLimit", { s: error.retryAfterSeconds ?? 0 });
    if (error.code === "settings_applying") text = t("error.settingsApplying");
    if (error.code === "unavailable") text = t("error.unavailable");
    if (error.code === "too_large") text = t("error.tooLarge");
    text = serverSentence(error.message, t) ?? text;
  }
  // a server sentence may start in lower case ("an account with this e-mail exists"); a 409 is not always a
  // change by someone else (duplicates, a quiz already answered), so its own sentence is shown as it is
  text = text.charAt(0).toUpperCase() + text.slice(1);
  return <Alert variant="destructive" role="alert" id={id} icon>{text}</Alert>;
}

/** The head of a page or section: title, one line of description, actions on the right. The course sections are
 *  level 2 (the h1 is in the top bar); a page outside a course passes level 1. */
export function PageHeader({ title, description, actions, level = 2 }:
  { title: ReactNode; description?: ReactNode; actions?: ReactNode; level?: 1 | 2 }) {
  const Heading = level === 1 ? "h1" : "h2";
  // a course section sets its own title, with the course code, in the course page
  useDocumentTitle(level === 1 && typeof title === "string" ? title : undefined);
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0 space-y-1">
        <Heading className={level === 1 ? "text-xl font-semibold tracking-tight" : "text-base font-semibold"}>{title}</Heading>
        {description && <p className="max-w-prose text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-end gap-2">{actions}</div>}
    </div>
  );
}

const SKELETONS = {
  list: () => (
    <div className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12 w-full rounded-lg" />)}</div>
  ),
  table: () => (
    <div className="space-y-px overflow-hidden rounded-lg border">
      <Skeleton className="h-9 w-full rounded-none" />
      {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-11 w-full rounded-none opacity-60" />)}
    </div>
  ),
  cards: () => (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-28 rounded-xl" />)}</div>
  ),
  form: () => (
    <div className="max-w-2xl space-y-4">
      {[0, 1, 2].map((i) => <div key={i} className="space-y-2"><Skeleton className="h-4 w-32" /><Skeleton className="h-9 w-full" /></div>)}
    </div>
  ),
  chat: () => (
    <div className="space-y-6">
      <Skeleton className="ml-auto h-10 w-2/5 rounded-2xl" />
      <div className="space-y-2"><Skeleton className="h-4 w-1/4" /><Skeleton className="h-4 w-full" /><Skeleton className="h-4 w-5/6" /></div>
    </div>
  ),
};

/** Loading state: skeletons shaped like the content, and the loading text for assistive technology. A whole page
 *  that is loading (`page`) also says so in the tab title instead of keeping the previous page's title. */
export function Loading({ variant = "list", page = false }: { variant?: keyof typeof SKELETONS; page?: boolean }) {
  const { t } = useI18n();
  useDocumentTitle(page ? t("app.loading") : undefined);
  const Shape = SKELETONS[variant];
  return (
    <div role="status" aria-busy="true">
      <span className="sr-only">{t("app.loading")}</span>
      <Shape />
    </div>
  );
}

/** Nothing to show yet: an icon, a short title, the explaining sentence and, where there is one, the next step. */
export function EmptyState({ icon: Icon, title, children, action }:
  { icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-1.5 rounded-xl border border-dashed px-6 py-10 text-center">
      <span aria-hidden className="mb-2 flex size-10 items-center justify-center rounded-full bg-muted text-muted-foreground">
        <Icon className="size-5" />
      </span>
      <p className="text-sm font-semibold">{title}</p>
      {children && <p className="max-w-sm text-sm text-muted-foreground">{children}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

/** A single number with its label, for the class overview. */
export function StatCard({ label, value, icon: Icon }: { label: string; value: ReactNode; icon?: LucideIcon }) {
  return (
    <div className="rounded-2xl border bg-card p-4 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">{label}</p>
        {Icon && (
          <span aria-hidden className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-tint-teal text-tint-teal-foreground">
            <Icon className="size-4" />
          </span>
        )}
      </div>
      <p className="mt-2 text-3xl font-bold tracking-tight tabular-nums">{value}</p>
    </div>
  );
}

/** A radio or checkbox option as a full-width selectable row; the native input stays visible. */
export const choiceRow = (selected: boolean) =>
  `flex cursor-pointer items-start gap-2.5 rounded-lg border px-3 py-2.5 text-sm transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring ${
    selected ? "border-primary bg-primary-soft" : "bg-card hover:bg-accent"}`;

/** A success line ("Saved", "Plan saved"): an icon and the text, announced politely. */
/** The class of a label whose field is required: a visible marker (CSS, so the label text stays the same). */
export const REQUIRED_LABEL = "after:ml-0.5 after:text-destructive after:content-['*']";

/** A short hint next to a disabled Save that says what is missing ("Fill in the title."). */
export function SaveHint({ children, id }: { children: ReactNode; id?: string }) {
  return <p id={id} className="text-xs text-muted-foreground">{children}</p>;
}

/** The character count of a text field, shown once it is near the limit (80 %). */
export function CharCount({ value, max }: { value: string; max: number }) {
  const { t } = useI18n();
  if (value.length < max * 0.8) return null;
  return <p className={`text-xs ${value.length >= max ? "text-destructive" : "text-muted-foreground"}`} aria-live="polite">
    {t("form.charCount", { n: value.length, max })}</p>;
}

export function StatusText({ children }: { children: ReactNode }) {
  return (
    <p role="status" className="flex items-center gap-1.5 text-sm text-success">
      <Check aria-hidden className="size-4 shrink-0" />
      <span>{children}</span>
    </p>
  );
}
