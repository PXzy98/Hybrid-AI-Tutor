import { lazy, Suspense } from "react";
import { Loader2, RotateCw, WifiOff } from "lucide-react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import { ApiError } from "./api/client";
import { useMe } from "./auth";
import AppShell from "./components/AppShell";
import { BrandMark } from "./components/shell/Sidebar";
import { Button } from "./components/ui/button";
import { Toaster } from "./components/ui/sonner";
import { Loading } from "./components/common";
import { useI18n } from "./i18n";
import { useDocumentTitle } from "./lib/useDocumentTitle";
import ChangePassword from "./pages/ChangePassword";
import CoursePicker from "./pages/CoursePicker";
import Join from "./pages/Join";
import Login from "./pages/Login";

const Admin = lazy(() => import("./pages/Admin"));
const CourseDashboard = lazy(() => import("./pages/CourseDashboard"));

/** Route guard driven by GET /auth/me: login first, then a pending password change. Wraps the pages in the shell. */
function Guard() {
  const { data: me, isLoading, isError, error, refetch, isFetching } = useMe();
  const location = useLocation();
  const { t } = useI18n();
  useDocumentTitle(isLoading ? t("app.loading") : undefined);
  if (isLoading) {
    return (
      <div aria-busy="true" className="flex h-dvh flex-col items-center justify-center gap-4">
        <BrandMark className="size-10" />
        <Loader2 aria-hidden className="size-5 animate-spin motion-reduce:animate-none text-muted-foreground" />
        <span className="sr-only">{t("app.loading")}</span>
      </div>
    );
  }
  if (isError) {
    return (
      <div className="flex h-dvh flex-col items-center justify-center gap-3 px-4 text-center">
        <span aria-hidden className="flex size-10 items-center justify-center rounded-full bg-muted text-muted-foreground"><WifiOff className="size-5" /></span>
        {/* the server answered but its database did not (Q6): say so rather than "not reachable" */}
        <p role="alert" className="max-w-sm text-sm">{t(error instanceof ApiError && error.code === "unavailable" ? "error.unavailable" : "app.unreachable")}</p>
        <Button type="button" variant="outline" size="sm" loading={isFetching} onClick={() => void refetch()}>
          <RotateCw aria-hidden />{t("app.retry")}
        </Button>
      </div>
    );
  }
  if (!me) return <Navigate to="/login" replace state={{ from: location.pathname + location.search + location.hash }} />;
  if (me.must_change_password && location.pathname !== "/change-password") {
    return <Navigate to="/change-password" replace />;
  }
  return <AppShell me={me} />;
}

export default function App() {
  return (
    <>
    <Toaster />
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/join" element={<Join />} />
      <Route element={<Guard />}>
        <Route path="/change-password" element={<ChangePassword />} />
        <Route path="/admin" element={<Suspense fallback={<Loading variant="list" page />}><Admin /></Suspense>} />
        <Route path="/courses" element={<CoursePicker />} />
        <Route path="/courses/:courseId/:tab?" element={<Suspense fallback={<Loading variant="list" page />}><CourseDashboard /></Suspense>} />
      </Route>
      <Route path="*" element={<Navigate to="/courses" replace />} />
    </Routes>
    </>
  );
}
