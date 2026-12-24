import { FormEvent, useState } from "react";
import { ArrowLeft, ArrowRight, Clapperboard, Eye, EyeOff, Sparkles } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { api, setToken } from "../services/api";
import { useAuth } from "../stores/auth";

export default function AuthPage() {
  const [mode, setMode] = useState<"login" | "register">("register");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { setUser } = useAuth();
  const navigate = useNavigate();
  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const result = mode === "register"
        ? await api.register(name, email, password)
        : await api.login(email, password);
      setToken(result.access_token);
      setUser(result.user);
      navigate("/app");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Something went wrong. Please try again.");
    } finally { setBusy(false); }
  }
  return <div className="auth-page">
    <div className="auth-left">
      <Link to="/" className="brand-lockup"><span className="brand-mark"><Clapperboard size={19} /></span><span>viralcut<span className="brand-ai">.ai</span></span></Link>
      <Link to="/" className="auth-back"><ArrowLeft size={15} /> Back to home</Link>
      <div className="auth-form-wrap">
        <span className="section-kicker">A FRESH CUT STARTS HERE</span>
        <h1>{mode === "register" ? "Make something\nworth watching." : "Welcome\nback."}</h1>
        <p>{mode === "register" ? "Create your account and give your ideas a little room to move." : "Pick up right where your next great edit begins."}</p>
        <form onSubmit={submit}>
          {mode === "register" && <label>Your name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="How should we call you?" required minLength={2} autoComplete="name" /></label>}
          <label>Email address<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" required autoComplete="email" /></label>
          <label>Password<div className="password-input"><input type={visible ? "text" : "password"} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 8 characters" required minLength={8} autoComplete={mode === "register" ? "new-password" : "current-password"} /><button type="button" onClick={() => setVisible(!visible)} aria-label={visible ? "Hide password" : "Show password"}>{visible ? <EyeOff size={17} /> : <Eye size={17} />}</button></div></label>
          {error && <div className="form-error" role="alert">{error}</div>}
          <button className="button button-primary auth-submit" disabled={busy}>{busy ? "One moment..." : mode === "register" ? "Create your account" : "Log in"} <ArrowRight size={16} /></button>
        </form>
        <div className="auth-switch">{mode === "register" ? "Already have an account?" : "New to ViralCut?"} <button onClick={() => { setMode(mode === "register" ? "login" : "register"); setError(""); }}>{mode === "register" ? "Log in" : "Create an account"}</button></div>
        <div className="auth-fine">By continuing, you agree to our Terms of Service and Privacy Policy.</div>
      </div>
      <span className="auth-copyright">© 2025 VIRALCUT AI</span>
    </div>
    <div className="auth-right"><div className="auth-art"><div className="art-glow" /><div className="art-ring ring-a" /><div className="art-ring ring-b" /><div className="art-card"><div className="art-card-top"><Sparkles size={15} /> YOUR NEXT STORY</div><div className="art-bars"><i /><i /><i /><i /><i /><i /><i /><i /></div><div className="art-caption">Find your <span>moment.</span></div><div className="art-timeline"><b /><i /><i /><b /><i /><i /><b /><i /></div><div className="art-card-foot"><span>● ANALYSIS, NOT PROMISES</span><span>01 / 04</span></div></div><div className="art-sticker"><Sparkles size={14} /> YOUR STORY, YOUR CALL</div></div><div className="auth-right-bottom"><strong>Every creator starts with a first cut.</strong><span>Make yours count.</span></div></div>
  </div>;
}
