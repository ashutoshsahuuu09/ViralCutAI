import { motion } from "framer-motion";
import { Activity, CircleHelp, Clapperboard, Film, LayoutDashboard, LogOut, Sparkles } from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../stores/auth";

export default function AppLayout() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <button className="brand-lockup" onClick={() => navigate("/app")} aria-label="ViralCut home">
          <span className="brand-mark"><Clapperboard size={19} /></span>
          <span>viralcut<span className="brand-ai">.ai</span></span>
        </button>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="side-nav">
          <NavLink to="/app" end className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}><LayoutDashboard size={17} /> Overview</NavLink>
          <NavLink to="/app" className="nav-item" onClick={(event) => { event.preventDefault(); navigate("/app"); window.setTimeout(() => document.getElementById("projects")?.scrollIntoView({ behavior: "smooth" }), 80); }}><Film size={17} /> My projects</NavLink>
        </nav>
        <div className="sidebar-card">
          <div className="sidebar-card-icon"><Sparkles size={16} /></div>
          <div className="sidebar-card-title">Your next edit,<br />made effortless.</div>
          <p>Drop in a video and let the creative flow.</p>
          <button className="sidebar-upgrade" onClick={() => { const input = document.getElementById("video-upload") as HTMLInputElement | null; if (input) input.click(); else navigate("/app"); }}>Create a video <span>↗</span></button>
        </div>
        <div className="sidebar-bottom">
          <div className="workspace-label">PREFERENCES</div>
          <span className="nav-item nav-disabled"><span className="nav-disabled-label">Settings</span><span className="coming-soon">SOON</span></span>
          <a className="nav-item" href="mailto:support@viralcut.ai"><CircleHelp size={17} /> Help center</a>
          <div className="profile-row">
            <div className="avatar">{user?.name?.slice(0, 1).toUpperCase() ?? "V"}</div>
            <div className="profile-copy"><strong>{user?.name ?? "Creator"}</strong><span>Free plan</span></div>
            <button className="icon-button" title="Sign out" onClick={() => { signOut(); navigate("/"); }}><LogOut size={16} /></button>
          </div>
        </div>
      </aside>
      <main className="app-main">
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }}>
          <Outlet />
        </motion.div>
        <div className="status-footer"><Activity size={13} /> Your creative workspace</div>
      </main>
    </div>
  );
}
