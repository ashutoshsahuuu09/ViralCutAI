import { useEffect } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { api, setToken } from "./services/api";
import { useAuth } from "./stores/auth";
import AuthPage from "./pages/AuthPage";
import Dashboard from "./pages/Dashboard";
import Landing from "./pages/Landing";
import Studio from "./pages/Studio";
import AppLayout from "./layouts/AppLayout";

export default function App() {
  const { user, setUser, signOut } = useAuth();

  useEffect(() => {
    if (!localStorage.getItem("viralcut_access_token")) return;
    api.me().then(setUser).catch(() => {
      setToken(null);
      signOut();
    });
  }, [setUser, signOut]);

  return (
    <Routes>
      <Route path="/" element={user ? <Navigate to="/app" replace /> : <Landing />} />
      <Route path="/auth" element={user ? <Navigate to="/app" replace /> : <AuthPage />} />
      <Route element={user ? <AppLayout /> : <Navigate to="/auth" replace />}>
        <Route path="/app" element={<Dashboard />} />
        <Route path="/studio/:projectId" element={<Studio />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
