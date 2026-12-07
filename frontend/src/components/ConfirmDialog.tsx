import { useCallback, useRef, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useI18n } from "@/i18n";

type Ask = { title: string; body: ReactNode; action: string; destructive?: boolean };

/** A question before an action that is hard to take back (retire, archive, remove, deactivate, change a role).
 *  `confirm(...)` opens the dialog and resolves to true when the user presses the action, false otherwise;
 *  render `dialog` once in the component. */
export function useConfirm(): [(ask: Ask) => Promise<boolean>, ReactNode] {
  const { t } = useI18n();
  const [ask, setAsk] = useState<Ask | null>(null);
  const resolver = useRef<((ok: boolean) => void) | null>(null);
  const settle = (ok: boolean) => {
    resolver.current?.(ok);
    resolver.current = null;
    setAsk(null);
  };
  const confirm = useCallback((next: Ask) => new Promise<boolean>((resolve) => {
    resolver.current?.(false);
    resolver.current = resolve;
    setAsk(next);
  }), []);
  const dialog = (
    <Dialog open={!!ask} onOpenChange={(open) => { if (!open) settle(false); }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{ask?.title}</DialogTitle>
          <DialogDescription>{ask?.body}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <DialogClose asChild><Button type="button" variant="outline">{t("end.cancel")}</Button></DialogClose>
          <Button type="button" variant={ask?.destructive ? "destructive" : "default"} onClick={() => settle(true)}>{ask?.action}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
  return [confirm, dialog];
}
