import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useMemo } from "react";
import {
  BrowserRouter,
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import type { ReactNode } from "react";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { Shell } from "./components/Shell";
import type { Role } from "./types";

const Dashboard = lazy(() =>
  import("./pages/Dashboard").then((module) => ({ default: module.Dashboard })),
);
const Login = lazy(() =>
  import("./pages/Login").then((module) => ({ default: module.Login })),
);
const ReportsPage = lazy(() =>
  import("./pages/ReportsPage").then((module) => ({ default: module.ReportsPage })),
);
const LandingPage = lazy(() =>
  import("./pages/LandingPage").then((module) => ({ default: module.LandingPage })),
);
const ClaimDetailPage = lazy(() =>
  import("./pages/ClaimDetailPage").then((module) => ({ default: module.ClaimDetailPage })),
);
const SelfInspectionPage = lazy(() =>
  import("./pages/SelfInspectionPage").then((module) => ({ default: module.SelfInspectionPage })),
);
const InspectionPage = lazy(() =>
  import("./pages/InspectionPage").then((module) => ({ default: module.InspectionPage })),
);
const VideoSessionPage = lazy(() =>
  import("./pages/VideoSessionPage").then((module) => ({ default: module.VideoSessionPage })),
);
const NotificationsPage = lazy(() =>
  import("./pages/NotificationsPage").then((module) => ({ default: module.NotificationsPage })),
);
const ResourcePage = lazy(() =>
  import("./pages/ResourcePage").then((module) => ({ default: module.ResourcePage })),
);

const resourceRoles: Record<string, Role[]> = {
  customers: ["CUSTOMER", "AGENT", "CLAIMS_OFFICER", "MANAGER", "ADMIN"],
  vehicles: ["CUSTOMER", "AGENT", "CLAIMS_OFFICER", "MANAGER", "ADMIN"],
  policies: ["CUSTOMER", "AGENT", "CLAIMS_OFFICER", "MANAGER", "ADMIN"],
  accidents: ["CUSTOMER", "AGENT", "CLAIMS_OFFICER", "MANAGER", "ADMIN"],
  claims: ["CUSTOMER", "AGENT", "CLAIMS_OFFICER", "SURVEYOR", "FINANCE", "MANAGER", "ADMIN"],
  surveyors: ["CLAIMS_OFFICER", "MANAGER", "ADMIN"],
  inspections: ["CUSTOMER", "CLAIMS_OFFICER", "SURVEYOR", "MANAGER", "ADMIN"],
  assessments: ["CUSTOMER", "CLAIMS_OFFICER", "SURVEYOR", "MANAGER", "ADMIN"],
  settlements: ["CUSTOMER", "FINANCE", "MANAGER", "ADMIN"],
  payments: ["CUSTOMER", "FINANCE", "MANAGER", "ADMIN"],
  users: ["ADMIN"],
};

function ProtectedRoute() {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="app-loading"><div className="loading-mark" /><span>Preparing your workspace…</span></div>;
  if (user) return <Outlet />;
  // Signed-out visitors to the home page see the public landing page.
  if (location.pathname === "/") {
    return <Suspense fallback={<RouteLoading />}><LandingPage /></Suspense>;
  }
  return <Navigate to="/login" replace />;
}

function Lazy({ children }: { children: ReactNode }) {
  return <Suspense fallback={<RouteLoading />}>{children}</Suspense>;
}

function RoleRoute({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth();
  return user && roles.includes(user.role) ? children : <Navigate to="/" replace />;
}

function ApplicationRoutes() {
  const { user } = useAuth();
  const resourceRoutes = useMemo(
    () =>
      Object.entries(resourceRoles).map(([key, roles]) => (
        <Route
          key={key}
          path={`/${key}`}
          element={
            <RoleRoute roles={roles}>
              <Suspense fallback={<RouteLoading />}>
                <ResourcePage resourceKey={key} />
              </Suspense>
            </RoleRoute>
          }
        />
      )),
    [],
  );
  return (
    <Routes>
      <Route
        path="/login"
        element={
          user ? <Navigate to="/" replace /> : (
            <Suspense fallback={<RouteLoading />}><Login /></Suspense>
          )
        }
      />
      <Route element={<ProtectedRoute />}>
        <Route element={<Shell />}>
          <Route index element={<Suspense fallback={<RouteLoading />}><Dashboard /></Suspense>} />
          {resourceRoutes}
          <Route path="/claims/:claimId" element={<Lazy><ClaimDetailPage /></Lazy>} />
          <Route
            path="/inspections/:inspectionId/self"
            element={
              <RoleRoute roles={["CUSTOMER", "AGENT", "CLAIMS_OFFICER", "SURVEYOR", "MANAGER", "ADMIN"]}>
                <Lazy><SelfInspectionPage /></Lazy>
              </RoleRoute>
            }
          />
          <Route
            path="/inspections/:inspectionId"
            element={
              <RoleRoute roles={["CUSTOMER", "CLAIMS_OFFICER", "SURVEYOR", "MANAGER", "ADMIN"]}>
                <Lazy><InspectionPage /></Lazy>
              </RoleRoute>
            }
          />
          <Route
            path="/video-sessions/:sessionId"
            element={
              <RoleRoute roles={["CUSTOMER", "SURVEYOR"]}>
                <Lazy><VideoSessionPage /></Lazy>
              </RoleRoute>
            }
          />
          <Route path="/notifications" element={<Lazy><NotificationsPage /></Lazy>} />
          <Route
            path="/reports"
            element={
              <RoleRoute roles={["FINANCE", "MANAGER", "ADMIN"]}>
                <Suspense fallback={<RouteLoading />}><ReportsPage /></Suspense>
              </RoleRoute>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Route>
    </Routes>
  );
}

function RouteLoading() {
  return <div className="app-loading"><div className="loading-mark" /><span>Loading section…</span></div>;
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 15_000 },
    mutations: { retry: 0 },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter><ApplicationRoutes /></BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
