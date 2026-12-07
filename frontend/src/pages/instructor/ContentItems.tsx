import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Eye } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { api, type CheckItemFull, type Course, type Difficulty, type Kc, type Misconception } from "@/api/endpoints";
import { ErrorNote } from "@/components/common";
import { useConfirm } from "@/components/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/i18n";
import { capitalize } from "@/lib/utils";
import { ItemEditDialog, MisconceptionSelect, itemLabel } from "./ContentEdit";

const LEVELS: Difficulty[] = ["basic", "intermediate", "advanced"];
const CHOICES = ["A", "B", "C", "D"] as const;
type Choice = (typeof CHOICES)[number];
type Status = CheckItemFull["status"];
const STATUSES: Status[] = ["draft", "active", "retired"];

/** Check items: filter, review one by one, publish drafts (one or many), edit, retire, add. Imported and
 *  AI-accepted drafts stay hidden from students until they are published here. */
export function ItemsCard({ course }: { course: Course }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const modules = useQuery({ queryKey: ["modules", course.id], queryFn: () => api.modules(course.id) });
  const kcs = useQuery({ queryKey: ["kcs", course.id], queryFn: () => api.kcs(course.id) });
  const items = useQuery({ queryKey: ["check-items", course.id], queryFn: () => api.checkItems(course.id) });
  const misconceptions = useQuery({ queryKey: ["misconceptions", course.id], queryFn: () => api.misconceptions(course.id) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["check-items", course.id] });

  const [filter, setFilter] = useState({ module: 0, kc: 0, status: "" as Status | "all" | "", level: "" as Difficulty | "", text: "" });
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [reviewId, setReviewId] = useState<number | null>(null);
  const [notice, setNotice] = useState("");

  const kcById = useMemo(() => new Map((kcs.data ?? []).map((k) => [k.id, k])), [kcs.data]);
  const all = items.data ?? [];
  const drafts = all.filter((it) => it.status === "draft").length;
  // until the instructor picks a status, show the drafts first when there are any: they are the work to do
  const status = filter.status || (drafts ? "draft" : "all");
  const text = filter.text.trim().toLowerCase();
  const shown = all.filter((it) => {
    const kc = kcById.get(it.kc_id);
    return (!filter.module || kc?.module_id === filter.module) && (!filter.kc || it.kc_id === filter.kc)
      && (status === "all" || it.status === status) && (!filter.level || it.level === filter.level)
      && (!text || it.code.toLowerCase().includes(text) || it.stem.toLowerCase().includes(text));
  });
  const kcChoices = (kcs.data ?? []).filter((k) => !filter.module || k.module_id === filter.module);
  const chosen = shown.filter((it) => selected.has(it.id));

  const setStatus = useMutation({
    mutationFn: async ({ ids, to }: { ids: number[]; to: "active" | "retired" }) => {
      for (const id of ids) await api.updateCheckItem(course.id, id, { status: to });
      return { count: ids.length, to };
    },
    onSuccess: ({ count, to }) => {
      setSelected(new Set());
      setNotice(t(to === "active" ? "content.publishedCount" : "content.retiredCount", { count }));
      void refresh();
    },
    onSettled: () => void refresh(),
  });
  const [confirm, confirmDialog] = useConfirm();
  // retiring takes items out of every check for good, so it is asked first; publishing is not
  const change = async (ids: number[], to: "active" | "retired", done?: () => void) => {
    if (to === "retired" && !(await confirm({ title: t("confirm.retireItems", { count: ids.length }), body: t("confirm.retireItemsBody"),
                                             action: t("content.retire"), destructive: true }))) return;
    setNotice("");
    setStatus.mutate({ ids, to }, { onSuccess: done });
  };
  const toggle = (id: number) => setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const selectable = shown.filter((it) => it.status !== "retired");
  const allChosen = selectable.length > 0 && selectable.every((it) => selected.has(it.id));

  return (
    <Card>
      <CardHeader><CardTitle>{t("content.items")}</CardTitle><CardDescription>{t("content.itemsHint")}</CardDescription></CardHeader>
      <CardContent className="space-y-4">
        <ErrorNote error={items.error ?? setStatus.error} />
        {confirmDialog}
        {drafts > 0 && <p className="text-sm">{t("content.draftsWaiting", { count: drafts })}</p>}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" role="group" aria-label={t("content.filterItems")}>
          <div className="grid gap-1.5"><Label htmlFor="f-module">{t("content.module")}</Label>
            <Select id="f-module" value={filter.module} onChange={(e) => setFilter({ ...filter, module: Number(e.target.value), kc: 0 })}>
              <option value={0}>{t("content.any")}</option>
              {modules.data?.map((m) => <option key={m.id} value={m.id}>{m.title}</option>)}
            </Select></div>
          <div className="grid gap-1.5"><Label htmlFor="f-kc">{t("content.kc")}</Label>
            <Select id="f-kc" value={filter.kc} onChange={(e) => setFilter({ ...filter, kc: Number(e.target.value) })}>
              <option value={0}>{t("content.any")}</option>
              {kcChoices.map((k) => <option key={k.id} value={k.id}>{k.code} {k.name}</option>)}
            </Select></div>
          <div className="grid gap-1.5"><Label htmlFor="f-status">{t("content.statusLabel")}</Label>
            <Select id="f-status" value={status} onChange={(e) => setFilter({ ...filter, status: e.target.value as Status | "all" })}>
              <option value="all">{t("content.any")}</option>
              {STATUSES.map((s) => <option key={s} value={s}>{capitalize(t(`content.status.${s}`))}</option>)}
            </Select></div>
          <div className="grid gap-1.5"><Label htmlFor="f-level">{t("content.level")}</Label>
            <Select id="f-level" value={filter.level} onChange={(e) => setFilter({ ...filter, level: e.target.value as Difficulty })}>
              <option value="">{t("content.any")}</option>
              {LEVELS.map((l) => <option key={l} value={l}>{capitalize(t(`band.${l}`))}</option>)}
            </Select></div>
          <div className="grid gap-1.5"><Label htmlFor="f-text">{t("content.search")}</Label>
            <Input id="f-text" type="search" value={filter.text} onChange={(e) => setFilter({ ...filter, text: e.target.value })} /></div>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <label className="flex items-center gap-2">
            <input type="checkbox" className="accent-primary" checked={allChosen} disabled={!selectable.length}
                   onChange={() => setSelected(allChosen ? new Set() : new Set(selectable.map((it) => it.id)))} />
            {t("content.selectShown")}
          </label>
          <span className="text-muted-foreground" aria-live="polite">{t("content.shownCount", { shown: shown.length, total: all.length })}</span>
          <span className="ml-auto flex gap-2">
            <Button type="button" size="sm" loading={setStatus.isPending} disabled={setStatus.isPending || !chosen.some((it) => it.status === "draft")}
                    onClick={() => change(chosen.filter((it) => it.status === "draft").map((it) => it.id), "active")}>
              {t("content.publishSelected", { count: chosen.filter((it) => it.status === "draft").length })}</Button>
            <Button type="button" size="sm" variant="outline" disabled={setStatus.isPending || !chosen.length}
                    onClick={() => change(chosen.map((it) => it.id), "retired")}>{t("content.retireSelected", { count: chosen.length })}</Button>
          </span>
        </div>
        {notice && <p role="status" className="text-sm text-muted-foreground">{notice}</p>}
        <ul className="divide-y text-sm">
          {shown.map((it) => {
            const kc = kcById.get(it.kc_id);
            return (
              <li key={it.id} className="flex flex-wrap items-start justify-between gap-2 py-2">
                <span className="flex min-w-0 flex-1 basis-64 gap-2">
                  {it.status !== "retired"
                    ? <input type="checkbox" className="mt-1 accent-primary" aria-label={t("content.selectItem", { name: itemLabel(it) })}
                             checked={selected.has(it.id)} onChange={() => toggle(it.id)} />
                    : <span className="w-[13px] shrink-0" />}
                  <span className="min-w-0">
                    <span className="font-medium">{it.code}</span> {it.stem}
                    <span className="mt-1 flex flex-wrap gap-1">
                      <Badge variant={it.status === "active" ? "success" : "secondary"}>{capitalize(t(`content.status.${it.status}`))}</Badge>
                      <Badge variant="outline">{capitalize(t(`band.${it.level}`))}</Badge>
                      {kc && <Badge variant="outline" title={kc.name}>{kc.code}</Badge>}
                      <Badge variant="outline">{t("content.answerIs", { key: it.answer })}</Badge>
                    </span>
                  </span>
                </span>
                <span className="flex shrink-0 flex-wrap gap-1">
                  <Button type="button" size="sm" variant="outline" aria-label={t("content.reviewFor", { name: itemLabel(it) })} onClick={() => setReviewId(it.id)}><Eye aria-hidden />{t("content.review")}</Button>
                  {it.status === "draft" && (
                    <Button type="button" size="sm" aria-label={t("content.publishFor", { name: itemLabel(it) })} disabled={setStatus.isPending} onClick={() => change([it.id], "active")}>{t("content.publish")}</Button>
                  )}
                  {it.status !== "retired" && (<>
                    <ItemEditDialog course={course} item={it} misconceptions={misconceptions.data ?? []} onSaved={() => setNotice(t("settings.saved"))} />
                    <Button type="button" size="sm" variant="outline" aria-label={t("content.retireFor", { name: itemLabel(it) })} disabled={setStatus.isPending} onClick={() => change([it.id], "retired")}>{t("content.retire")}</Button>
                  </>)}
                </span>
              </li>
            );
          })}
          {items.data && all.length === 0 && <li className="py-2 text-muted-foreground">{t("content.noItems")}</li>}
          {items.data && all.length > 0 && shown.length === 0 && <li className="py-2 text-muted-foreground">{t("content.noItemsShown")}</li>}
        </ul>
        <ItemReviewDialog list={shown} id={reviewId} onId={setReviewId} kcById={kcById}
                          misconceptions={misconceptions.data ?? []} busy={setStatus.isPending} error={setStatus.error}
                          onChange={change} />
        <AddItemForm course={course} kcs={(kcs.data ?? []).filter((k) => k.status !== "retired")} misconceptions={misconceptions.data ?? []} onCreated={refresh} />
      </CardContent>
    </Card>
  );
}

/** One check item in full (all options, the correct one marked, the explanation, KC, level and misconception
 *  tags), with Previous / Next through the filtered list, so a set of drafts can be reviewed in one go. */
function ItemReviewDialog({ list, id, onId, kcById, misconceptions, busy, error, onChange }: {
  list: CheckItemFull[]; id: number | null; onId: (id: number | null) => void; kcById: Map<number, Kc>;
  misconceptions: Misconception[]; busy: boolean; error: Error | null;
  onChange: (ids: number[], to: "active" | "retired", done?: () => void) => void;
}) {
  const { t } = useI18n();
  // the item stays open after Publish even when the status filter would now hide it: keep it until Next
  const [held, setHeld] = useState<CheckItemFull | null>(null);
  const live = list.find((it) => it.id === id);
  const item = live ?? (held?.id === id ? held : null);
  const index = live ? list.indexOf(live) : -1;
  // where the item was in the list: once Publish removes it, Next goes on to the item that took its place and
  // Previous to the one before, instead of back to the start
  const lastIndex = useRef(0);
  useEffect(() => { if (index >= 0) lastIndex.current = index; }, [index]);
  const mcText = new Map(misconceptions.map((m) => [m.code, m.statement]));
  const target = (d: -1 | 1) => index >= 0 ? list[index + d] : list[d === 1 ? lastIndex.current : lastIndex.current - 1];
  const go = (d: -1 | 1) => {
    const next = target(d);
    if (next) { setHeld(next); onId(next.id); }
  };
  const kc = item ? kcById.get(item.kc_id) : undefined;
  // the held copy (shown once the status filter hides the item) changes only when the server accepted it
  const setTo = (it: CheckItemFull, to: "active" | "retired") => onChange([it.id], to, () => setHeld({ ...it, status: to }));
  return (
    <Dialog open={id !== null && !!item} onOpenChange={(open) => { if (!open) onId(null); }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        {item && (<>
          <DialogHeader>
            <DialogTitle>{t("content.reviewTitle", { code: item.code })}</DialogTitle>
            <DialogDescription>{index >= 0 ? t("content.reviewPosition", { n: index + 1, total: list.length }) : t("content.reviewOutside")}</DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm">
            <div className="flex flex-wrap gap-1">
              <Badge variant={item.status === "active" ? "success" : "secondary"}>{capitalize(t(`content.status.${item.status}`))}</Badge>
              <Badge variant="outline">{capitalize(t(`band.${item.level}`))}</Badge>
              {kc && <Badge variant="outline">{kc.code} {kc.name}</Badge>}
            </div>
            <p className="font-medium">{item.stem}</p>
            <ol className="space-y-2">
              {CHOICES.map((c) => {
                const o = item.options[c];
                const right = c === item.answer;
                return (
                  <li key={c} className={`rounded-md border p-2 ${right ? "border-primary bg-primary/5" : ""}`}>
                    <span className="font-medium">{c}.</span> {o?.text}
                    {right && <span className="ml-2 font-medium text-primary">{t("content.correctMark")}</span>}
                    {o?.misconception && (
                      <span className="block text-xs text-muted-foreground">
                        {t("content.revealsMisconception", { code: o.misconception, text: mcText.get(o.misconception) ?? "" })}
                      </span>
                    )}
                  </li>
                );
              })}
            </ol>
            <div><span className="font-medium">{t("content.explanation")}:</span> {item.explanation || <span className="text-muted-foreground">{t("content.noExplanation")}</span>}</div>
          </div>
          <ErrorNote error={error} />
          <div className="flex flex-wrap items-center gap-2 border-t pt-3">
            <Button type="button" size="sm" variant="outline" disabled={!target(-1)} onClick={() => go(-1)}><ChevronLeft aria-hidden />{t("content.previous")}</Button>
            <Button type="button" size="sm" variant="outline" disabled={!target(1)} onClick={() => go(1)}>{t("content.next")}<ChevronRight aria-hidden /></Button>
            <span className="ml-auto flex gap-2">
              {item.status === "draft" && <Button type="button" size="sm" disabled={busy} onClick={() => setTo(item, "active")}>{t("content.publish")}</Button>}
              {item.status !== "retired" && <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => setTo(item, "retired")}>{t("content.retire")}</Button>}
            </span>
          </div>
        </>)}
      </DialogContent>
    </Dialog>
  );
}

function AddItemForm({ course, kcs, misconceptions, onCreated }: { course: Course; kcs: Kc[]; misconceptions: Misconception[]; onCreated: () => void }) {
  const { t } = useI18n();
  const blank = { kc_id: 0, code: "", level: "basic" as Difficulty, stem: "", answer: "A" as Choice, explanation: "",
    options: { A: "", B: "", C: "", D: "" }, tags: { A: "", B: "", C: "", D: "" } as Record<Choice, string> };
  const [form, setForm] = useState(blank);
  // a chosen KC that is no longer offered (retired meanwhile) falls back to the first one, with its tags cleared:
  // the select must never show one KC while the form sends another
  const kept = kcs.some((k) => k.id === form.kc_id);
  const kcId = kept ? form.kc_id : kcs[0]?.id || 0;
  const tags = kept || !form.kc_id ? form.tags : blank.tags;
  const create = useMutation({
    mutationFn: () => api.createCheckItem(course.id, {
      kc_id: kcId, code: form.code, level: form.level, stem: form.stem, answer: form.answer, explanation: form.explanation,
      options: Object.fromEntries(CHOICES.map((c) => [c, { text: form.options[c], misconception: c === form.answer ? null : tags[c] || null }])),
    }),
    onSuccess: () => { setForm({ ...blank, kc_id: kcId }); onCreated(); },
  });
  return (
    <form className="grid gap-3 border-t pt-4 sm:grid-cols-2" onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }} aria-label={t("content.addItem")}>
      <div className="grid gap-1.5"><Label htmlFor="it-kc">{t("content.kc")}</Label>
        <Select id="it-kc" value={kcId} onChange={(e) => setForm({ ...form, kc_id: Number(e.target.value), tags: blank.tags })}>
          {kcs.map((k) => <option key={k.id} value={k.id}>{k.code} {k.name}</option>)}
        </Select></div>
      <div className="grid gap-1.5"><Label htmlFor="it-code">{t("content.itemCode")}</Label>
        <Input id="it-code" autoCapitalize="off" autoCorrect="off" spellCheck={false} value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required /></div>
      <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="it-stem">{t("content.stem")}</Label>
        <Textarea id="it-stem" value={form.stem} onChange={(e) => setForm({ ...form, stem: e.target.value })} required /></div>
      {CHOICES.map((c) => (
        <div key={c} className="grid gap-1.5">
          <Label htmlFor={`it-opt-${c}`}>{t("content.option", { key: c })}</Label>
          <Textarea id={`it-opt-${c}`} rows={2} value={form.options[c]} onChange={(e) => setForm({ ...form, options: { ...form.options, [c]: e.target.value } })} required />
          {c !== form.answer && (
            <MisconceptionSelect id={`it-mc-${c}`} choice={c} kcId={kcId} misconceptions={misconceptions} value={tags[c]}
                                 onChange={(v) => setForm({ ...form, kc_id: kcId, tags: { ...tags, [c]: v } })} />
          )}
        </div>
      ))}
      <div className="grid gap-1.5"><Label htmlFor="it-answer">{t("content.answer")}</Label>
        <Select id="it-answer" value={form.answer} onChange={(e) => setForm({ ...form, answer: e.target.value as Choice })}>
          {CHOICES.map((c) => <option key={c} value={c}>{c}</option>)}
        </Select></div>
      <div className="grid gap-1.5"><Label htmlFor="it-level">{t("content.level")}</Label>
        <Select id="it-level" value={form.level} onChange={(e) => setForm({ ...form, level: e.target.value as Difficulty })}>
          {LEVELS.map((l) => <option key={l} value={l}>{capitalize(t(`band.${l}`))}</option>)}
        </Select></div>
      <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="it-expl">{t("content.explanation")}</Label>
        <Textarea id="it-expl" value={form.explanation} onChange={(e) => setForm({ ...form, explanation: e.target.value })} /></div>
      <ErrorNote error={create.error} />
      <div className="sm:col-span-2"><Button type="submit" disabled={create.isPending || !kcId}>{t("content.addItem")}</Button></div>
    </form>
  );
}
