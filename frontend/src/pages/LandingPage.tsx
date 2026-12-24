import {
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  History,
  LockKeyhole,
  ShieldCheck,
  UserCheck,
  Video,
} from "lucide-react";
import { Link } from "react-router-dom";

const steps = [
  {
    title: "Report the accident",
    body: "Tell us what happened and which policy and vehicle it involves. It takes a few minutes.",
  },
  {
    title: "Photograph the damage",
    body: "A guided checklist walks you through six photos: front, rear, both sides, the odometer and a close-up.",
  },
  {
    title: "Meet a surveyor on video",
    body: "If more is needed, a surveyor inspects the car with you over a live call. Visits are arranged only when the call isn't enough.",
  },
  {
    title: "Get a decision and payment",
    body: "A claims officer reviews the surveyor's report and decides. You follow each step, through to payment.",
  },
];

const promises = [
  {
    icon: UserCheck,
    title: "People make the decisions",
    body: "Your photos help a surveyor, but they never approve a claim on their own. A claims officer always decides.",
  },
  {
    icon: LockKeyhole,
    title: "Private by default",
    body: "Photos and documents are stored privately and open only through links that expire within minutes.",
  },
  {
    icon: ShieldCheck,
    title: "Calls aren't recorded",
    body: "Video inspections are live only. Just you and your assigned surveyor can join.",
  },
  {
    icon: History,
    title: "A record of every step",
    body: "Each change to your claim is logged, and you're notified when something needs you.",
  },
];

const roles = [
  { title: "Policyholders", body: "File claims, upload evidence from your phone and join video inspections." },
  { title: "Surveyors", body: "See your assigned inspections, record findings and submit reports." },
  { title: "Claims teams", body: "Request evidence, schedule inspections and approve assessments." },
  { title: "Finance", body: "Settle approved claims and track payments to completion." },
];

export function LandingPage() {
  return (
    <div className="landing">
      <header className="landing-nav">
        <Link to="/" className="landing-brand" aria-label="claimcare-portal home">
          <span className="brand-mark"><ShieldCheck size={16} strokeWidth={1.75} /></span>
          <span>claimcare-portal</span>
        </Link>
        <nav aria-label="Landing">
          <a href="#how-it-works">How it works</a>
          <a href="#trust">Your data</a>
          <Link to="/login">Sign in</Link>
          <Link className="button button-primary" to="/login?mode=register">Start a claim</Link>
        </nav>
      </header>

      <main>
        <section className="landing-hero">
          <div className="landing-hero-copy">
            <p className="eyebrow">Motor claims, mostly from your phone</p>
            <h1>Show us the damage without waiting for a visit</h1>
            <p className="landing-lead">
              File your claim, photograph the car with a guided checklist and meet a surveyor on a
              video call. A trained claims officer makes the decision, and you can see every step.
            </p>
            <div className="landing-cta">
              <Link className="button button-primary" to="/login?mode=register">
                Start a claim <ArrowRight size={16} strokeWidth={1.5} />
              </Link>
              <Link className="button button-secondary" to="/login">I already have an account</Link>
            </div>
          </div>

          <div className="landing-preview" aria-hidden="true">
            <div className="preview-card">
              <div className="preview-head">
                <div>
                  <span className="case-ref">CLM-20261223</span>
                  <strong>Collision claim</strong>
                </div>
                <span className="status-badge status-inspection-pending">Inspection pending</span>
              </div>
              <ol className="preview-steps">
                <li className="preview-done"><CheckCircle2 size={16} strokeWidth={1.5} /><span>Claim submitted</span><time>Mon 09:12</time></li>
                <li className="preview-done"><CheckCircle2 size={16} strokeWidth={1.5} /><span>6 of 6 photos uploaded</span><time>Mon 09:31</time></li>
                <li className="preview-now"><Video size={16} strokeWidth={1.5} /><span>Video inspection with surveyor</span><time>Tue 14:00</time></li>
                <li><ClipboardCheck size={16} strokeWidth={1.5} /><span>Surveyor report</span><time>—</time></li>
                <li><CheckCircle2 size={16} strokeWidth={1.5} /><span>Decision and payment</span><time>—</time></li>
              </ol>
            </div>
            <div className="preview-card photo-card">
              <div className="photo-card-head">
                <strong>Photo checklist</strong>
                <span>6 of 6</span>
              </div>
              <CarDiagram />
            </div>
          </div>
        </section>

        <section className="landing-section" id="how-it-works">
          <h2>How a claim works</h2>
          <ol className="landing-steps">
            {steps.map(({ title, body }, index) => (
              <li key={title}>
                <span className="landing-step-number">0{index + 1}</span>
                <h3>{title}</h3>
                <p>{body}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="landing-section landing-trust" id="trust">
          <h2>What you can rely on</h2>
          <div className="landing-promises">
            {promises.map(({ icon: Icon, title, body }) => (
              <article key={title}>
                <Icon size={18} strokeWidth={1.5} />
                <div>
                  <h3>{title}</h3>
                  <p>{body}</p>
                </div>
              </article>
            ))}
          </div>
        </section>

        <section className="landing-section">
          <h2>One workspace for everyone on the claim</h2>
          <div className="landing-roles">
            {roles.map((role) => (
              <article key={role.title}>
                <h3>{role.title}</h3>
                <p>{role.body}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="landing-final">
          <h2>Had an accident?</h2>
          <p>Create an account and start your claim now. You can add photos as soon as it's filed.</p>
          <Link className="button button-primary" to="/login?mode=register">
            Start a claim <ArrowRight size={16} strokeWidth={1.5} />
          </Link>
        </section>
      </main>

      <footer className="landing-footer">
        <span>claimcare-portal · Digital motor claims</span>
        <span>Staff accounts are issued by your administrator.</span>
      </footer>
    </div>
  );
}

// The six self-inspection photos, drawn on a top-down car facing right.
// Left and right are the driver's sides, so "Left" is the top edge.
function CarDiagram() {
  const done = [
    { x: 330, y: 104, label: "Front", lx: 346, ly: 108, anchor: "start" },
    { x: 70, y: 104, label: "Rear", lx: 54, ly: 108, anchor: "end" },
    { x: 200, y: 28, label: "Left", lx: 216, ly: 32, anchor: "start" },
    { x: 200, y: 180, label: "Right", lx: 216, ly: 184, anchor: "start" },
    { x: 214, y: 104, label: "Odometer", lx: 198, ly: 108, anchor: "end" },
  ] as const;
  return (
    <svg className="car-diagram" viewBox="0 0 400 208" role="img" aria-label="Six photo points around the car, all taken">
      <g className="car-wheels">
        <rect x="112" y="46" width="40" height="14" rx="5" />
        <rect x="112" y="148" width="40" height="14" rx="5" />
        <rect x="246" y="46" width="40" height="14" rx="5" />
        <rect x="246" y="148" width="40" height="14" rx="5" />
      </g>
      <path className="car-body" d="M112 54 H262 C292 54 314 66 318 86 V122 C314 142 292 154 262 154 H112 C94 154 82 142 82 124 V84 C82 66 94 54 112 54 Z" />
      <path className="car-glass" d="M236 66 C246 74 250 88 250 104 C250 120 246 134 236 142 L222 132 C226 124 228 114 228 104 C228 94 226 84 222 76 Z" />
      <path className="car-glass" d="M120 70 L136 78 C134 86 133 95 133 104 C133 113 134 122 136 130 L120 138 C116 128 114 116 114 104 C114 92 116 80 120 70 Z" />
      <rect className="car-roof" x="140" y="72" width="80" height="64" rx="10" />
      <ellipse className="car-mirror" cx="226" cy="52" rx="7" ry="4" />
      <ellipse className="car-mirror" cx="226" cy="156" rx="7" ry="4" />
      <g className="car-damage">
        <circle cx="96" cy="136" r="15" />
        <path d="M89 131 L100 139 M93 128 L103 135" />
      </g>
      <text className="car-label car-label-damage" x="96" y="176" textAnchor="middle">Close-up</text>
      {done.map((point) => (
        <g key={point.label}>
          <circle className="car-point" cx={point.x} cy={point.y} r="8" />
          <path className="car-check" d={`M${point.x - 3.5} ${point.y} l2.5 2.5 l4.5 -5`} />
          <text className="car-label" x={point.lx} y={point.ly} textAnchor={point.anchor}>{point.label}</text>
        </g>
      ))}
    </svg>
  );
}
