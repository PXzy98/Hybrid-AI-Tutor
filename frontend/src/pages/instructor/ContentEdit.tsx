import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pencil } from "lucide-react";
import { useState, type FormEvent } from "react";

import { api, type CheckItemFull, type Course, type Difficulty, type Kc, type Misconception } from "@/api/endpoints";
import { CharCount, ErrorNote, REQUIRED_LABEL, SaveHint } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/i18n";
import { capitalize } from "@/lib/utils";

const CHOICES = ["A", "B", "C", "D"] as const;
const LEVELS: Difficulty[] = ["basic", "intermediate", "advanced"];

/** The misconception a wrong option reveals: the course's misconceptions of the item's KC (and the current
 *  tag, even when it belongs elsewhere or is retired, so saving never drops it silently). */
export function MisconceptionSelect({ id, choice, kcId, misconceptions, value, onChange }: {
  id: string; choice: string; kcId: number; misconceptions: Misconception[]; value: string; onChange: (code: string) => void;
}) {
  const { t } = useI18n();
  const own = misconceptions.filter((m) => m.kc_id === kcId && m.status !== "retired");
  const extra = value && !own.some((m) => m.code === value) ? [value] : [];
  return (
    <div className="grid gap-1">
      <Label htmlFor={id} className="text-xs font-normal text-muted-foreground">{t("content.misconceptionFor", { key: choice })}</Label>
      <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{t("content.noMisconception")}</option>
        {own.map((m) => <option key={m.code} value={m.code}>{m.code}: {m.statement.length > 80 ? `${m.statement.slice(0, 80)}…` : m.statement}</option>)}
        {extra.map((code) => <option key={code} value={code}>{code}</option>)}
      </Select>
    </div>
  );
}

/** What a screen reader hears for a check item button: the code and the start of the question. */
export const itemLabel = (item: { code: string; stem: string }) =>
  item.stem.length > 60 ? `${item.code}: ${item.stem.slice(0, 60).trimEnd()}…` : `${item.code}: ${item.stem}`;

/** Edit the wording of a knowledge component (V18): name and definition. The code, the module and the
 *  learners' records stay; a change of meaning is a retire and a new KC. */
export function KcEditDialog({ course, kc, onSaved }: { course: Course; kc: Kc; onSaved: () => void }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const initial = { name: kc.name, definition: kc.definition };
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(initial);
  const save = useMutation({
    mutationFn: () => api.updateKc(course.id, kc.id, form),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["kcs", course.id] });
      setOpen(false);
      onSaved();
    },
  });
  const p = `kc-${kc.id}`;
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }
  return (
    <Dialog open={open} onOpenChange={(next) => { setOpen(next); if (next) { setForm(initial); save.reset(); } }}>
      <DialogTrigger asChild>
        <Button type="button" size="sm" variant="outline" aria-label={t("content.editFor", { name: kc.name })}><Pencil aria-hidden />{t("models.edit")}</Button>
      </DialogTrigger>
      <DialogContent>
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t("content.editKcTitle", { code: kc.code })}</DialogTitle>
            <DialogDescription>{t("content.editKcHint")}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-1.5"><Label htmlFor={`${p}-name`} className={REQUIRED_LABEL}>{t("content.kcName")}</Label>
            <Input id={`${p}-name`} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required aria-required maxLength={200} /></div>
          <div className="grid gap-1.5"><Label htmlFor={`${p}-def`}>{t("content.definition")}</Label>
            <Textarea id={`${p}-def`} value={form.definition} onChange={(e) => setForm({ ...form, definition: e.target.value })} maxLength={4000} />
            <CharCount value={form.definition} max={4000} /></div>
          <ErrorNote error={save.error} />
          <DialogFooter className="items-center">
            {!form.name.trim() && <SaveHint id={`${p}-hint`}>{t("content.fillName")}</SaveHint>}
            <Button loading={save.isPending} type="submit" aria-describedby={form.name.trim() ? undefined : `${p}-hint`} disabled={save.isPending || !form.name.trim()}>{save.isPending ? t("settings.saving") : t("settings.save")}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Edit a check item (V18): question, option texts, explanation, level and the misconception each wrong option
 *  reveals. The code, the knowledge component and the correct answer stay. */
export function ItemEditDialog({ course, item, misconceptions = [], onSaved }: {
  course: Course; item: CheckItemFull; misconceptions?: Misconception[]; onSaved: () => void;
}) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const initial = {
    stem: item.stem, explanation: item.explanation, level: item.level as Difficulty,
    options: Object.fromEntries(CHOICES.map((c) => [c, item.options[c]?.text ?? ""])) as Record<(typeof CHOICES)[number], string>,
    tags: Object.fromEntries(CHOICES.map((c) => [c, item.options[c]?.misconception ?? ""])) as Record<(typeof CHOICES)[number], string>,
  };
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(initial);
  const save = useMutation({
    mutationFn: () => api.updateCheckItem(course.id, item.id, {
      stem: form.stem, explanation: form.explanation,
      ...(form.level !== item.level ? { level: form.level } : {}),
      options: Object.fromEntries(CHOICES.map((c) => [c, { text: form.options[c], misconception: form.tags[c] || null }])),
    }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["check-items", course.id] });
      setOpen(false);
      onSaved();
    },
  });
  const p = `it-${item.id}`;
  const blank = !form.stem.trim() || CHOICES.some((c) => !form.options[c].trim());
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }
  return (
    <Dialog open={open} onOpenChange={(next) => { setOpen(next); if (next) { setForm(initial); save.reset(); } }}>
      <DialogTrigger asChild>
        <Button type="button" size="sm" variant="outline" aria-label={t("content.editFor", { name: itemLabel(item) })}><Pencil aria-hidden />{t("models.edit")}</Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t("content.editItemTitle", { code: item.code })}</DialogTitle>
            <DialogDescription>{t("content.editMeaningHint")}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-1.5"><Label htmlFor={`${p}-stem`} className={REQUIRED_LABEL}>{t("content.stem")}</Label>
            <Textarea id={`${p}-stem`} value={form.stem} onChange={(e) => setForm({ ...form, stem: e.target.value })} required aria-required maxLength={2000} />
            <CharCount value={form.stem} max={2000} /></div>
          {CHOICES.map((c) => (
            <div key={c} className="grid gap-1.5">
              <Label htmlFor={`${p}-opt-${c}`} className={REQUIRED_LABEL}>{c === item.answer ? t("content.optionCorrect", { key: c }) : t("content.option", { key: c })}</Label>
              <Textarea id={`${p}-opt-${c}`} rows={2} value={form.options[c]} onChange={(e) => setForm({ ...form, options: { ...form.options, [c]: e.target.value } })} required aria-required maxLength={1000} />
              {(c !== item.answer || form.tags[c]) && (
                <MisconceptionSelect id={`${p}-mc-${c}`} choice={c} kcId={item.kc_id} misconceptions={misconceptions} value={form.tags[c]}
                                     onChange={(v) => setForm({ ...form, tags: { ...form.tags, [c]: v } })} />
              )}
            </div>
          ))}
          <div className="grid gap-1.5"><Label htmlFor={`${p}-expl`}>{t("content.explanation")}</Label>
            <Textarea id={`${p}-expl`} value={form.explanation} onChange={(e) => setForm({ ...form, explanation: e.target.value })} maxLength={4000} /></div>
          <div className="grid gap-1.5"><Label htmlFor={`${p}-level`}>{t("content.level")}</Label>
            <Select id={`${p}-level`} value={form.level} onChange={(e) => setForm({ ...form, level: e.target.value as Difficulty })}>
              {LEVELS.map((l) => <option key={l} value={l}>{capitalize(t(`band.${l}`))}</option>)}
            </Select></div>
          <ErrorNote error={save.error} />
          <DialogFooter className="items-center">
            {blank && <SaveHint id={`${p}-hint`}>{t("content.fillItem")}</SaveHint>}
            <Button loading={save.isPending} type="submit" aria-describedby={blank ? `${p}-hint` : undefined} disabled={save.isPending || blank}>{save.isPending ? t("settings.saving") : t("settings.save")}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
