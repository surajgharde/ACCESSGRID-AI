import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, errorMessage } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { Card, SectionTitle } from "@/components/ui/Card";
import { Alert, EmptyState, SeverityBadge } from "@/components/ui/Feedback";
import { Field, Input, Select } from "@/components/ui/Field";
import { formatDate, titleCase } from "@/lib/utils";
import type {
  AuthorityIssue,
  MobilityProfile,
  Page,
  RepairCandidate,
  RepairPlan,
  Simulation,
} from "@/types/api";

const PROFILE_OPTIONS: Array<[MobilityProfile, string]> = [
  ["GENERAL", "General"],
  ["WHEELCHAIR", "Wheelchair"],
  ["ELDERLY", "Elderly"],
  ["STROLLER", "Stroller"],
];

export default function OptimizationPage() {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [issueId, setIssueId] = useState("");
  const [action, setAction] = useState("Repair crossing and restore accessible passage");
  const [cost, setCost] = useState("50000");
  const [costSource, setCostSource] = useState("OFFICER_ESTIMATE");
  const [selected, setSelected] = useState<string[]>([]);
  const [profiles, setProfiles] = useState<MobilityProfile[]>(["GENERAL", "WHEELCHAIR"]);
  const [simulationName, setSimulationName] = useState("Repair impact simulation");
  const [planName, setPlanName] = useState("Budget-aware repair plan");
  const [budget, setBudget] = useState("150000");
  const [simulation, setSimulation] = useState<Simulation | null>(null);
  const [plan, setPlan] = useState<RepairPlan | null>(null);

  const issues = useQuery({
    queryKey: ["authority-issues-for-candidates"],
    queryFn: () => apiFetch<Page<AuthorityIssue>>("/authority/issues", { query: { page: 1, page_size: 100 } }),
  });
  const candidates = useQuery({
    queryKey: ["repair-candidates"],
    queryFn: () => apiFetch<RepairCandidate[]>("/authority/repair-candidates"),
  });
  const simulations = useQuery({
    queryKey: ["simulations"],
    queryFn: () => apiFetch<Page<Simulation>>("/authority/simulations", { query: { page: 1, page_size: 10 } }),
  });
  const plans = useQuery({
    queryKey: ["repair-plans"],
    queryFn: () => apiFetch<Page<RepairPlan>>("/authority/repair-plans", { query: { page: 1, page_size: 10 } }),
  });

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["repair-candidates"] });
    await queryClient.invalidateQueries({ queryKey: ["simulations"] });
    await queryClient.invalidateQueries({ queryKey: ["repair-plans"] });
  };

  const createCandidate = useMutation({
    mutationFn: () =>
      apiFetch<RepairCandidate>("/authority/repair-candidates", {
        method: "POST",
        body: {
          issue_id: issueId,
          action,
          estimated_cost: Number(cost),
          cost_source: costSource,
          currency: "INR",
        },
      }),
    onSuccess: async (created) => {
      setSelected((previous) => [...previous, created.id]);
      await refresh();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const runSimulation = useMutation({
    mutationFn: () =>
      apiFetch<Simulation>("/authority/simulations", {
        method: "POST",
        body: { name: simulationName, candidate_ids: selected, profiles },
      }),
    onSuccess: async (created) => {
      setSimulation(created);
      await refresh();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const createPlan = useMutation({
    mutationFn: () =>
      apiFetch<RepairPlan>("/authority/repair-plans", {
        method: "POST",
        body: { name: planName, budget: Number(budget), candidate_ids: selected, profiles },
      }),
    onSuccess: async (created) => {
      setPlan(created);
      await refresh();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const selectedCandidates = useMemo(
    () => (candidates.data ?? []).filter((candidate) => selected.includes(candidate.id)),
    [candidates.data, selected],
  );
  const selectedCost = selectedCandidates.reduce((total, candidate) => total + (candidate.estimated_cost ?? 0), 0);

  const toggleProfile = (profile: MobilityProfile) => {
    setProfiles((previous) =>
      previous.includes(profile) ? previous.filter((item) => item !== profile) : [...previous, profile],
    );
  };

  return (
    <div className="space-y-5">
      <SectionTitle
        eyebrow="Repair intelligence"
        title="Counterfactual simulation & budget-aware planning"
        description="Simulations run on an isolated copy of the pedestrian graph. Costs must be supplied by an authorised user; the platform never fabricates repair costs."
      />

      {error ? <Alert tone="error">{error}</Alert> : null}

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <div className="space-y-4">
          <Card>
            <h2 className="font-display text-lg font-semibold">Create a repair candidate</h2>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              <Field label="Issue">
                <Select value={issueId} onChange={(event) => setIssueId(event.target.value)}>
                  <option value="">Select an issue…</option>
                  {(issues.data?.items ?? []).map((issue) => (
                    <option key={issue.id} value={issue.id}>
                      {issue.public_reference} · {issue.title.slice(0, 50)}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Action">
                <Input value={action} onChange={(event) => setAction(event.target.value)} />
              </Field>
              <Field label="Estimated cost (INR)" hint="User-provided estimate only.">
                <Input type="number" min={0} value={cost} onChange={(event) => setCost(event.target.value)} />
              </Field>
              <Field label="Cost source">
                <Select value={costSource} onChange={(event) => setCostSource(event.target.value)}>
                  <option value="OFFICER_ESTIMATE">Officer estimate</option>
                  <option value="CITIZEN_ESTIMATE">Citizen estimate</option>
                  <option value="CONTRACTOR_QUOTE">Contractor quote</option>
                  <option value="DEMO">Synthetic demo estimate</option>
                </Select>
              </Field>
            </div>
            <Button
              className="mt-3"
              loading={createCandidate.isPending}
              disabled={!issueId || action.trim().length < 5}
              onClick={() => createCandidate.mutate()}
            >
              Create candidate
            </Button>
          </Card>

          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold">Candidate repairs</h2>
              <span className="chip">
                {selected.length} selected · ₹{selectedCost.toLocaleString("en-IN")}
              </span>
            </div>
            {candidates.isLoading ? <p className="mt-3 text-sm text-muted-foreground">Loading candidates…</p> : null}
            {candidates.data?.length ? (
              <div className="mt-3 space-y-2">
                {candidates.data.map((candidate) => (
                  <label
                    key={candidate.id}
                    className={`flex cursor-pointer gap-3 rounded-xl border p-3 ${
                      selected.includes(candidate.id) ? "border-civic-300 bg-civic-50/60" : "border-border"
                    }`}
                  >
                    <input
                      type="checkbox"
                      className="mt-1 h-4 w-4"
                      checked={selected.includes(candidate.id)}
                      onChange={(event) =>
                        setSelected((previous) =>
                          event.target.checked
                            ? [...previous, candidate.id]
                            : previous.filter((id) => id !== candidate.id),
                        )
                      }
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        {candidate.issue_severity ? <SeverityBadge severity={candidate.issue_severity} /> : null}
                        <span className="font-mono text-[11px] text-muted-foreground">{candidate.issue_reference}</span>
                        <span className={`chip ${candidate.estimated_cost === null ? "bg-amber-50 text-amber-900" : ""}`}>
                          {candidate.estimated_cost !== null
                            ? `₹${candidate.estimated_cost.toLocaleString("en-IN")}`
                            : "cost not provided"}
                        </span>
                        {candidate.cost_source ? <span className="chip">{candidate.cost_source.replace(/_/g, " ")}</span> : null}
                      </div>
                      <p className="mt-1 text-sm font-medium">{candidate.issue_title}</p>
                      <p className="text-xs text-muted-foreground">{candidate.action}</p>
                    </div>
                  </label>
                ))}
              </div>
            ) : (
              <div className="mt-3">
                <EmptyState title="No repair candidates" description="Create a candidate with a user-provided cost." />
              </div>
            )}
          </Card>

          {simulation ? (
            <Card>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-display text-lg font-semibold">Simulation: {simulation.name}</h2>
                <span className="chip">{simulation.solver_status}</span>
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-3">
                <div className="rounded-xl bg-muted/50 p-3">
                  <p className="label">Benefit score</p>
                  <p className="mt-1 font-display text-xl font-semibold">
                    {String(simulation.metrics.benefit_score ?? "—")}
                  </p>
                </div>
                <div className="rounded-xl bg-muted/50 p-3">
                  <p className="label">Sampled origins</p>
                  <p className="mt-1 font-display text-xl font-semibold">
                    {String(simulation.metrics.origins_sampled ?? "—")}
                  </p>
                </div>
                <div className="rounded-xl bg-muted/50 p-3">
                  <p className="label">Dependencies</p>
                  <p className="mt-1 font-display text-xl font-semibold">
                    {Array.isArray(simulation.metrics.dependencies) ? simulation.metrics.dependencies.length : 0}
                  </p>
                </div>
              </div>
              <p className="mt-2 text-xs text-muted-foreground">
                {String(simulation.metrics.simulation_notice ?? "Simulated: operational graph unchanged.")}
              </p>
              {Array.isArray(simulation.metrics.dependencies) && simulation.metrics.dependencies.length ? (
                <pre className="mt-2 max-h-40 overflow-auto rounded-lg bg-muted/50 p-3 text-xs">
                  {JSON.stringify(simulation.metrics.dependencies, null, 2)}
                </pre>
              ) : null}
            </Card>
          ) : null}

          {plan ? (
            <Card>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-display text-lg font-semibold">Plan: {plan.name}</h2>
                <span className="chip">{plan.solver_status}</span>
              </div>
              <div className="mt-2 grid gap-2 sm:grid-cols-4">
                {[
                  ["Budget", plan.budget],
                  ["Estimated cost", plan.total_estimated_cost],
                  ["Remaining", plan.remaining_budget],
                  ["Selected", plan.items.length],
                ].map(([label, value]) => (
                  <div key={String(label)} className="rounded-lg bg-muted/50 p-2 text-sm">
                    <p className="label">{String(label)}</p>
                    <p className="mt-0.5 font-semibold">{String(value)}</p>
                  </div>
                ))}
              </div>
              <div className="mt-3 space-y-2">
                {plan.items.map((item) => (
                  <div key={item.candidate_id} className="flex items-center justify-between rounded-lg border border-border/70 p-2 text-xs">
                    <span>{item.issue_reference}</span>
                    <span className="font-semibold">₹{item.cost.toLocaleString("en-IN")}</span>
                  </div>
                ))}
              </div>
              <p className="mt-2 text-xs text-muted-foreground">{plan.optimality}</p>
              <details className="mt-2">
                <summary className="cursor-pointer text-xs font-semibold text-primary">Compare baselines</summary>
                <pre className="mt-2 max-h-64 overflow-auto rounded-lg bg-muted/50 p-3 text-[11px]">
                  {JSON.stringify(plan.baselines, null, 2)}
                </pre>
              </details>
            </Card>
          ) : null}
        </div>

        <div className="space-y-4">
          <Card>
            <h2 className="font-display text-lg font-semibold">Evaluate selected repairs</h2>
            <Field label="Mobility profiles modelled" className="mt-2">
              <div className="grid grid-cols-2 gap-2 text-xs">
                {PROFILE_OPTIONS.map(([value, label]) => (
                  <label key={value} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={profiles.includes(value)}
                      onChange={() => toggleProfile(value)}
                      className="h-4 w-4 rounded border-border text-primary"
                    />
                    {label}
                  </label>
                ))}
              </div>
            </Field>
            <Field label="Simulation name" className="mt-3">
              <Input value={simulationName} onChange={(event) => setSimulationName(event.target.value)} />
            </Field>
            <Button
              className="mt-2 w-full"
              variant="outline"
              loading={runSimulation.isPending}
              disabled={!selected.length || !profiles.length}
              onClick={() => runSimulation.mutate()}
            >
              Run isolated simulation
            </Button>
            <div className="mt-4 border-t border-border/70 pt-3">
              <Field label="Repair plan name">
                <Input value={planName} onChange={(event) => setPlanName(event.target.value)} />
              </Field>
              <Field label="Available budget (INR)" className="mt-2">
                <Input type="number" min={0} value={budget} onChange={(event) => setBudget(event.target.value)} />
              </Field>
              <Button
                className="mt-2 w-full"
                loading={createPlan.isPending}
                disabled={!selected.length || !profiles.length}
                onClick={() => createPlan.mutate()}
              >
                Optimise within budget
              </Button>
              <p className="mt-2 text-[11px] text-muted-foreground">
                Candidate costs are required. Candidates without costs are excluded and listed in the plan assumptions.
                Small candidate sets use exhaustive subset evaluation; larger sets use bounded greedy selection.
              </p>
            </div>
          </Card>

          <Card>
            <h2 className="font-display text-lg font-semibold">Recent simulations</h2>
            <div className="mt-2 space-y-2 text-xs">
              {(simulations.data?.items ?? []).slice(0, 5).map((item) => (
                <div key={item.id} className="flex items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold">{item.name}</p>
                    <p className="text-muted-foreground">{formatDate(item.created_at)}</p>
                  </div>
                  <span className="chip">{String(item.metrics.benefit_score ?? "—")}</span>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <h2 className="font-display text-lg font-semibold">Recent plans</h2>
            <div className="mt-2 space-y-2 text-xs">
              {(plans.data?.items ?? []).slice(0, 5).map((item) => (
                <div key={item.id} className="flex items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold">{item.name}</p>
                    <p className="text-muted-foreground">{formatDate(item.created_at)}</p>
                  </div>
                  <span className="chip">{item.solver_status}</span>
                </div>
              ))}
            </div>
          </Card>

          <Alert tone="warning" title="Simulation boundary">
            Results are labelled simulated. They do not modify the live graph, do not certify accessibility and use
            deterministic graph samples rather than real population counts.
          </Alert>
        </div>
      </div>
    </div>
  );
}
