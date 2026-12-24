import { motion } from "framer-motion";
import { ArrowDown, ArrowRight, ArrowUpRight, Check, ChevronDown, Clapperboard, Play, Sparkles, WandSparkles } from "lucide-react";
import { Link } from "react-router-dom";

const features = [
  ["01", "Find the moments", "Transcription and scene context help surface the moments worth keeping.", "⌕"],
  ["02", "Shape the story", "Get a structured edit plan, then make the creative calls yourself.", "✳"],
  ["03", "Make it yours", "Render real cuts and captions with FFmpeg. Refine the result in your workflow.", "↗"],
];

export default function Landing() {
  return (
    <div className="landing">
      <header className="landing-nav">
        <Link to="/" className="brand-lockup"><span className="brand-mark"><Clapperboard size={19} /></span><span>viralcut<span className="brand-ai">.ai</span></span></Link>
        <nav className="landing-links"><a href="#how">How it works</a><a href="#features">Features</a><a href="#faq">FAQ</a></nav>
        <div className="nav-actions"><Link className="nav-login" to="/auth">Log in</Link><Link className="button button-small button-light" to="/auth">Start creating <ArrowRight size={15} /></Link></div>
      </header>
      <main>
        <section className="hero">
          <div className="hero-grain" />
          <div className="hero-copy">
            <motion.div className="eyebrow" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}><span className="eyebrow-pulse" /> YOUR CREATIVE CO-PILOT</motion.div>
            <motion.h1 initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.07 }}>Less editing.<br /><span>More impact.</span></motion.h1>
            <motion.p className="hero-description" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.18 }}>Turn long recordings into thoughtful, publish-ready videos. Your story stays yours — the busywork doesn't.</motion.p>
            <motion.div className="hero-buttons" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.24 }}><Link to="/auth" className="button button-primary">Create your first edit <ArrowRight size={16} /></Link><a className="text-link" href="#how"><span className="play-ring"><Play size={11} fill="currentColor" /></span> See how it works</a></motion.div>
            <div className="hero-proof"><div className="proof-avatars"><span>J</span><span>M</span><span>A</span><span>+</span></div><div><strong>Made for the makers</strong><small>Build something worth watching.</small></div></div>
          </div>
          <motion.div className="hero-visual" initial={{ opacity: 0, scale: 0.96, x: 16 }} animate={{ opacity: 1, scale: 1, x: 0 }} transition={{ delay: 0.2, duration: 0.65 }}>
            <div className="editor-window">
              <div className="window-top"><div className="window-dots"><i /><i /><i /></div><span>YOUR WORKSPACE</span><span className="window-live"><b /> READY TO CREATE</span></div>
              <div className="mock-editor">
                <div className="mock-sidebar"><span className="mock-logo"><Clapperboard size={15} /></span><span className="mock-nav selected">⌂</span><span className="mock-nav">▧</span><span className="mock-nav">✳</span><span className="mock-nav">⚙</span><span className="mock-avatar">Y</span></div>
                <div className="mock-content">
                  <div className="mock-greeting">YOUR STUDIO <Sparkles size={12} /></div>
                  <div className="mock-title">Good ideas deserve <span>great edits.</span></div>
                  <div className="mock-subtitle">A little less timeline. A lot more storytelling.</div>
                  <div className="mock-upload"><div className="upload-spark"><WandSparkles size={21} /></div><strong>Start with your footage</strong><small>Upload a video to begin your next edit</small><span className="mock-upload-btn">+ &nbsp; Upload a video</span><div className="mock-formats">MP4, MOV, WEBM <i>·</i> UP TO 2 GB</div></div>
                  <div className="mock-stat-label">YOUR CREATIVE SPACE <ArrowUpRight size={11} /></div>
                  <div className="mock-stats"><div><small>PROJECTS</small><strong>Make your first <em>→</em></strong></div><div><small>TIME SAVED</small><strong>More making, <em>less waiting</em></strong></div></div>
                </div>
              </div>
              <div className="float-note"><span className="float-icon"><WandSparkles size={13} /></span><div><strong>Every cut, your call.</strong><small>AI suggests. You direct.</small></div><Check size={14} className="float-check" /></div>
            </div>
            <div className="hero-orbit orbit-one" /><div className="hero-orbit orbit-two" />
          </motion.div>
          <div className="hero-scroll"><ArrowDown size={13} /> SCROLL TO EXPLORE</div>
        </section>
        <section className="promise-strip"><span>FOR THE PEOPLE WITH SOMETHING TO SAY</span><div className="promise-items"><span>CREATORS</span><i /> <span>EDUCATORS</span><i /> <span>SMALL TEAMS</span><i /> <span>STORYTELLERS</span></div></section>
        <section className="how-section" id="how">
          <div className="section-top"><div><span className="section-kicker">A BETTER WAY TO GET THERE</span><h2>Your footage has a story.<br /><span>Let's find it.</span></h2></div><p>From the first upload to the final frame, stay in control of the creative — while we help with the tedious parts.</p></div>
          <div className="feature-grid" id="features">{features.map(([n, title, copy, icon]) => <article className="feature-card" key={n}><div className="feature-top"><span>{n} / 03</span><span className="feature-icon">{icon}</span></div><h3>{title}</h3><p>{copy}</p><div className="feature-line" /></article>)}</div>
          <div className="feature-note"><Sparkles size={16} /><span>AI makes suggestions, not promises. Your audience decides what resonates.</span></div>
        </section>
        <section className="cta-section"><div className="cta-glow" /><div className="section-kicker">YOUR NEXT GREAT VIDEO STARTS HERE</div><h2>Make room for<br /><span>the good stuff.</span></h2><p>Bring your footage. Bring your point of view. We'll meet you at the edit.</p><Link className="button button-light" to="/auth">Start creating for free <ArrowRight size={16} /></Link><small>No credit card needed to get started</small></section>
        <section className="faq-section" id="faq"><div><span className="section-kicker">GOOD QUESTIONS</span><h2>Before you<br />press play.</h2><p>Real answers, no hype.</p></div><div className="faq-list">{[["Does ViralCut promise my video will go viral?", "No. ViralCut offers analysis-based editing guidance; performance depends on your audience, platform, and many factors outside any tool's control."], ["What happens to my footage?", "Uploaded media is stored in your configured private S3 bucket. You control access through your account; deployment operators should configure retention to fit their policy."], ["Can I edit the AI's suggestions?", "Yes. Review the moments and edit settings before rendering. AI suggestions are a starting point, not a replacement for your creative judgment."]].map(([q, a]) => <details key={q}><summary>{q}<ChevronDown size={17} /></summary><p>{a}</p></details>)}</div></section>
      </main>
      <footer className="landing-footer"><Link to="/" className="brand-lockup"><span className="brand-mark"><Clapperboard size={18} /></span><span>viralcut<span className="brand-ai">.ai</span></span></Link><span>From raw footage to viral-ready content — without the promises.</span><span>© 2025 VIRALCUT AI</span></footer>
    </div>
  );
}
