import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import type { Pagination } from "@/types/api";

const steps = [
  {
    title: "Report what you see",
    body: "Upload a photo, short video, audio note or written description in Marathi, Hindi or English. Add a verified location.",
  },
  {
    title: "Review AI observations",
    body: "Gemini proposes a structured civic issue. You review and correct every observation before anything is submitted.",
  },
  {
    title: "Join the public record",
    body: "Moderated issues appear on the live map. Duplicate reports add evidence and independent confirmations.",
  },
  {
    title: "Follow the repair",
    body: "Authorities assign and resolve work. Before-and-after evidence enters independent verification before closure.",
  },
];

const capabilities = [
  {
    title: "Accessible pedestrian routing",
    body: "Profile-aware routes for wheelchair users, elderly pedestrians and parents with strollers. Known stairs and missing ramps are hard barriers — never silently routed.",
    tone: "bg-civic-50 text-civic-800",
    icon: "♿",
  },
  {
    title: "Mobility impact modelling",
    body: "Deterministic graph analysis shows which modelled origin–destination pairs lose access — clearly separated from observed facts.",
    tone: "bg-amber-50 text-amber-900",
    icon: "↯",
  },
  {
    title: "Repair intelligence",
    body: "Counterfactual repair simulation and budget-constrained planning using user-provided costs. No invented numbers.",
    tone: "bg-sky-50 text-sky-900",
    icon: "◫",
  },
  {
    title: "Proof-of-access verification",
    body: "AI compares before and after evidence, but a human verifier always makes the decision. Administrative closure is not accessibility certification.",
    tone: "bg-emerald-50 text-emerald-900",
    icon: "✔",
  },
];

export default function HomePage() {
  const issueCount = useQuery({
    queryKey: ["home-issue-count"],
    queryFn: () => apiFetch<{ pagination: Pagination }>("/issues?page=1&page_size=1"),
  });

  return (
    <div className="flex flex-col gap-14 pb-10">
      <section className="grid gap-8 lg:grid-cols-[1.2fr_0.8fr] lg:items-center">
        <div className="animate-fade-up">
          <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-civic-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-civic-800">
            <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
            Pune &amp; Pimpri-Chinchwad pilot · civic intelligence
          </div>
          <h1 className="font-display text-4xl font-bold leading-[1.08] tracking-tight text-foreground sm:text-5xl lg:text-6xl">
            Infrastructure that works for{" "}
            <span className="bg-gradient-to-r from-civic-700 via-civic-500 to-saffron-500 bg-clip-text text-transparent">
              every pedestrian.
            </span>
          </h1>
          <p className="mt-5 max-w-2xl text-base leading-relaxed text-muted-foreground sm:text-lg">
            ACCESSGRID AI turns citizen photographs, multilingual descriptions and municipal workflows into a
            transparent map of civic infrastructure — and models who loses access when a crossing, footpath or ramp
            fails.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/report">
              <Button size="lg">Report an issue</Button>
            </Link>
            <Link to="/map">
              <Button size="lg" variant="outline">
                Explore the live map
              </Button>
            </Link>
            <Link to="/routes">
              <Button size="lg" variant="ghost">
                Plan an accessible route →
              </Button>
            </Link>
          </div>
          <div className="mt-8 flex flex-wrap gap-x-8 gap-y-3 text-sm text-muted-foreground">
            <div>
              <p className="font-display text-2xl font-semibold text-foreground">
                {issueCount.data?.pagination.total ?? "—"}
              </p>
              <p>public issues tracked</p>
            </div>
            <div>
              <p className="font-display text-2xl font-semibold text-foreground">4</p>
              <p>mobility profiles modelled</p>
            </div>
            <div>
              <p className="font-display text-2xl font-semibold text-foreground">3</p>
              <p>languages supported in reports</p>
            </div>
          </div>
        </div>

        <Card className="relative overflow-hidden border-civic-200/70 bg-gradient-to-br from-white via-civic-50/60 to-white p-6">
          <div className="absolute -right-10 -top-10 h-36 w-36 rounded-full bg-secondary/15 blur-2xl" />
          <div className="relative">
            <p className="label text-primary">What this platform refuses to do</p>
            <h2 className="mt-2 font-display text-xl font-semibold">Civic tech with explicit limits</h2>
            <ul className="mt-4 space-y-3 text-sm text-muted-foreground">
              {[
                "Never invents GPS coordinates from a photograph.",
                "Never turns a model confidence into a probability.",
                "Never certifies accessibility from AI output.",
                "Never calls an internal assignment a government submission.",
                "Never fabricates repair costs or affected population counts.",
              ].map((item) => (
                <li key={item} className="flex gap-2.5">
                  <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-civic-100 text-[10px] font-bold text-civic-800">
                    ✓
                  </span>
                  {item}
                </li>
              ))}
            </ul>
            <div className="mt-5 rounded-xl border border-border/70 bg-white/70 p-3 text-xs text-muted-foreground">
              Demo records are explicitly labelled <strong className="text-foreground">DEMO</strong>. Synthetic data
              never represents real officials or real government accounts.
            </div>
          </div>
        </Card>
      </section>

      <section>
        <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="label text-primary">How it works</p>
            <h2 className="mt-1 font-display text-2xl font-semibold md:text-3xl">From evidence to verified repair</h2>
          </div>
          <Link to="/map" className="link text-sm">
            See the live civic map →
          </Link>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {steps.map((step, index) => (
            <Card key={step.title} className="relative h-full">
              <span className="font-display text-3xl font-bold text-civic-200">0{index + 1}</span>
              <h3 className="mt-2 font-display text-lg font-semibold">{step.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{step.body}</p>
            </Card>
          ))}
        </div>
      </section>

      <section>
        <div className="mb-6">
          <p className="label text-primary">Intelligence with evidence boundaries</p>
          <h2 className="mt-1 font-display text-2xl font-semibold md:text-3xl">Built beyond the AI wrapper</h2>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          {capabilities.map((capability) => (
            <Card key={capability.title} className="flex gap-4">
              <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-xl ${capability.tone}`}>
                {capability.icon}
              </span>
              <div>
                <h3 className="font-display text-lg font-semibold">{capability.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{capability.body}</p>
              </div>
            </Card>
          ))}
        </div>
      </section>

      <section className="grid gap-4 rounded-3xl border border-civic-200 bg-civic-900 p-6 text-civic-50 sm:p-9 lg:grid-cols-[1fr_auto] lg:items-center">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-civic-200">For citizens and municipalities</p>
          <h2 className="mt-2 font-display text-2xl font-semibold text-white md:text-3xl">
            One shared evidence trail for every civic fix.
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-civic-100/80">
            Citizens keep ownership of their reports. Municipal teams get jurisdiction-separated workflows, explainable
            priorities and budget simulation. The public sees status history, not private reporter details.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Link to="/register">
            <Button size="lg" variant="secondary">
              Create a citizen account
            </Button>
          </Link>
          <Link to="/issues">
            <Button size="lg" variant="outline" className="border-white/30 bg-white/10 text-white hover:bg-white/20">
              Browse issues
            </Button>
          </Link>
        </div>
      </section>
    </div>
  );
}
