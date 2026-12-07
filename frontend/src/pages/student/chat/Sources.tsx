import type { AskResponse } from "@/api/endpoints";
import { useI18n } from "@/i18n";

/** A web address without its tracking parameters (utm_source=openai and the like), or null for anything that is
 *  not an http(s) address: only those become links. */
export function webAddress(source: string): string | null {
  if (!/^https?:\/\//i.test(source)) return null;
  try {
    const url = new URL(source);
    for (const key of [...url.searchParams.keys()]) if (/^utm_/i.test(key)) url.searchParams.delete(key);
    return url.toString();
  } catch {
    return null;
  }
}

/** The file name of a source without its internal folder path; a web address stays whole, without tracking
 *  parameters. */
export function sourceLabel(source: string): string {
  if (/^https?:\/\//i.test(source)) return webAddress(source) ?? source;
  return source.split(/[\\/]/).pop() || source;
}

/** A readable title: no file-ordering prefix ("01 lecture 1", "10_intro"), underscores as spaces, a capital first
 *  letter when the title has no capital at all (a title taken from a file name). Only a zero-padded number or one
 *  joined by an underscore counts as such a prefix: section numbers ("2.3 Kirchhoff's laws") and numbers that are
 *  part of the title ("3 phase power", "1.5 V cells") stay. A title that is already clean is unchanged. */
export function sourceTitle(title: string): string {
  let out = title.trim();
  if (!/^https?:\/\//i.test(out)) {
    out = out.replace(/^(?:0\d+[\s._)-]+|\d+_+)(?=\S)/, "").replace(/_+/g, " ").replace(/\s{2,}/g, " ").trim();
    if (out && out === out.toLowerCase()) out = out.charAt(0).toUpperCase() + out.slice(1);
  }
  return out || title;
}

/** The course material an answer cites. The API returns no passage text, so there is no preview. */
export default function Sources({ sources }: { sources: NonNullable<AskResponse["sources"]> }) {
  const { t } = useI18n();
  return (
    <div>
      <p className="mb-1.5 text-xs font-medium text-muted-foreground">{t("chat.sources")}</p>
      <ul className="flex flex-wrap gap-2">
        {sources.map((s, i) => (
          <li key={`${s.source}:${s.title}:${i}`}
              className="flex max-w-72 min-w-0 items-start gap-2.5 rounded-xl border bg-card px-3 py-2 text-xs shadow-card">
            <span aria-hidden className="flex size-6 shrink-0 items-center justify-center rounded-md bg-tint-teal text-[0.6875rem] font-semibold tabular-nums text-tint-teal-foreground">
              {i + 1}
            </span>
            <span className="min-w-0">
              <span className="sr-only">[{i + 1}] </span>
              {/* m-6: a web source opens in a new tab; a course file has no address to open */}
              {webAddress(s.source)
                ? <a href={webAddress(s.source)!} target="_blank" rel="noopener noreferrer"
                     className="line-clamp-2 font-medium text-primary underline underline-offset-2">{sourceTitle(s.title)}</a>
                : <span className="line-clamp-2 font-medium">{sourceTitle(s.title)}</span>}
              {sourceLabel(s.source) !== s.title && <span title={sourceLabel(s.source)} className="block truncate text-muted-foreground">{sourceLabel(s.source)}</span>}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
