import { ArrowUp, Cloud, Square } from "lucide-react";
import { useLayoutEffect, useRef, type FormEvent, type Ref } from "react";

import type { Module } from "@/api/endpoints";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Tooltip } from "@/components/ui/tooltip";
import { useI18n } from "@/i18n";
import { scopeHint } from "./scopeHint";

const MAX_HEIGHT = 240;  // about 8 lines, then the field scrolls
// browsers with `field-sizing: content` grow the field in CSS; the others are measured in JS
const NATIVE_GROW = typeof CSS !== "undefined" && typeof CSS.supports === "function" && CSS.supports("field-sizing", "content");

type Props = {
  ref?: Ref<HTMLTextAreaElement>;
  value: string;
  onChange: (value: string) => void;
  onSubmit: (e: FormEvent | { preventDefault: () => void }) => void;
  onStop: () => void;
  pending: boolean;
  modules: readonly Pick<Module, "id" | "title">[];
  moduleId: number | null;
  onScopeChange: (moduleId: number | null) => void;
  localOnly: boolean;
};

/** The floating question box. Enter sends, Shift+Enter makes a new line; nothing is sent during an IME composition (keyCode 229 covers Safari).
 *  While an answer runs the send button becomes Stop. */
export default function Composer({ ref, value, onChange, onSubmit, onStop, pending, modules, moduleId, onScopeChange, localOnly }: Props) {
  const { t } = useI18n();
  const field = useRef<HTMLTextAreaElement | null>(null);
  const picker = useRef<HTMLSelectElement>(null);
  const hint = moduleId === null ? scopeHint(value, modules) : null;

  // grow with the text (no dependency): measure the content height after each change
  useLayoutEffect(() => {
    const el = field.current;
    if (!el || NATIVE_GROW) return;
    el.style.height = "auto";
    if (el.scrollHeight) el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT)}px`;
  }, [value]);

  function setRefs(el: HTMLTextAreaElement | null) {
    field.current = el;
    if (typeof ref === "function") ref(el);
    else if (ref) ref.current = el;
  }

  return (
    <>
      <form onSubmit={onSubmit}
            className="rounded-2xl border bg-card shadow-float transition-[border-color,box-shadow] focus-within:border-ring focus-within:ring-[3px] focus-within:ring-ring/30">
        <label htmlFor="question" className="sr-only">{t("chat.question")}</label>
        <textarea id="question" ref={setRefs} rows={1} placeholder={t("chat.placeholder")} value={value}
                  onChange={(e) => onChange(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing
                      && e.nativeEvent.keyCode !== 229) onSubmit(e); }}  // Safari ends the composition before the Enter that confirms it
                  style={{ maxHeight: MAX_HEIGHT }}
                  className="block w-full resize-none overflow-y-auto [field-sizing:content] bg-transparent px-4 pt-3.5 pb-1 text-[0.9375rem] leading-7 outline-hidden placeholder:text-muted-foreground" />
        <div className="flex items-center gap-2 px-3 pt-1 pb-2.5">
          <label htmlFor="chat-scope" className="sr-only">{t("chat.scopePicker")}</label>
          <Select id="chat-scope" ref={picker} value={moduleId ?? ""}
                  onChange={(e) => onScopeChange(e.target.value ? Number(e.target.value) : null)}
                  className="w-auto min-w-0 max-w-[75%] truncate">
            <option value="">{t("nav.wholeCourse")}</option>
            {modules.map((m) => <option key={m.id} value={m.id}>{m.title}</option>)}
          </Select>
          <div className="ml-auto shrink-0">
            {pending ? (
              <Tooltip content={t("chat.stop")} side="top">
                <Button type="button" size="icon" className="rounded-full" aria-label={t("chat.stop")} onClick={onStop}>
                  <Square aria-hidden className="size-3.5 fill-current" />
                </Button>
              </Tooltip>
            ) : (
              <Tooltip content={t("chat.send")} side="top">
                <Button type="submit" size="icon" className="rounded-full" aria-label={t("chat.send")} disabled={!value.trim()}>
                  <ArrowUp aria-hidden />
                </Button>
              </Tooltip>
            )}
          </div>
        </div>
      </form>
      <p aria-live="polite" className={hint ? "mt-2 px-2 text-xs text-muted-foreground" : "sr-only"}>
        {hint && t("chat.scopeHint")}
      </p>
      {hint && (
        <div className="mt-1 flex flex-wrap gap-1.5 px-2">
          {hint.length ? hint.map((m) => (
            <Button key={m.id} type="button" variant="outline" size="sm"
                    className="h-auto min-h-8 max-w-full wrap-anywhere whitespace-normal text-start text-xs"
                    onClick={() => { onScopeChange(m.id); field.current?.focus(); }}>
              {m.title}
            </Button>
          )) : (
            <Button type="button" variant="outline" size="sm" onClick={() => picker.current?.focus()}>
              {t("chat.scopeHintChoose")}
            </Button>
          )}
        </div>
      )}
      {!localOnly && <CloudNotice />}
    </>
  );
}

/** T8: the student is told before sending that a cloud model may see the (filtered) question. Always visible, never
 *  dismissible. */
export function CloudNotice() {
  const { t, lang } = useI18n();
  return (
    <div role="note" className="mt-2 space-y-0.5 px-2 text-xs text-muted-foreground">
      <p className="flex gap-1.5"><Cloud aria-hidden className="mt-0.5 size-3.5 shrink-0" /><span>{t("chat.cloudNotice")}</span></p>
      {lang !== "en" && <p className="pl-5">{t("chat.englishOnly")}</p>}
    </div>
  );
}
