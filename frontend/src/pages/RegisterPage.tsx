import { type FormEvent, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import { errorDetails, errorMessage } from "@/services/api";
import { Alert } from "@/components/ui/Feedback";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Field, Input, Select } from "@/components/ui/Field";

export default function RegisterPage() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    mobility_profile: "GENERAL",
  });
  const [error, setError] = useState<string | null>(null);
  const [details, setDetails] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/dashboard" replace />;

  const update = (key: keyof typeof form, value: string) => setForm((prev) => ({ ...prev, [key]: value }));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setDetails([]);
    try {
      await register({
        email: form.email,
        password: form.password,
        full_name: form.full_name,
        mobility_profile: form.mobility_profile,
      });
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      setDetails(errorDetails(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto grid max-w-5xl gap-8 py-6 lg:grid-cols-[420px_1fr] lg:items-center">
      <Card>
        <p className="label text-primary">Citizen account</p>
        <h1 className="mt-1 font-display text-2xl font-semibold">Create your account</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Public issues remain visible without an account. Sign in to report, confirm and follow updates.
        </p>
        <form className="mt-5 space-y-4" onSubmit={submit}>
          {error ? (
            <Alert tone="error" title={error}>
              {details.length ? <span>{details.join(" · ")}</span> : null}
            </Alert>
          ) : null}
          <Field label="Full name">
            <Input required minLength={2} value={form.full_name} onChange={(event) => update("full_name", event.target.value)} />
          </Field>
          <Field label="Email">
            <Input type="email" required value={form.email} onChange={(event) => update("email", event.target.value)} />
          </Field>
          <Field label="Password" hint="At least 10 characters with upper case, lower case and a number.">
            <Input
              type="password"
              required
              minLength={10}
              autoComplete="new-password"
              value={form.password}
              onChange={(event) => update("password", event.target.value)}
            />
          </Field>
          <Field label="Mobility profile (optional)">
            <Select value={form.mobility_profile} onChange={(event) => update("mobility_profile", event.target.value)}>
              <option value="GENERAL">General pedestrian</option>
              <option value="WHEELCHAIR">Wheelchair user</option>
              <option value="ELDERLY">Elderly pedestrian</option>
              <option value="STROLLER">Parent using stroller</option>
            </Select>
          </Field>
          <Button type="submit" className="w-full" loading={busy}>
            Create account
          </Button>
        </form>
        <p className="mt-4 text-center text-sm text-muted-foreground">
          Already registered?{" "}
          <Link to="/login" className="link">
            Sign in
          </Link>
        </p>
      </Card>

      <div className="hidden lg:block">
        <p className="label text-primary">What you control</p>
        <h2 className="mt-3 font-display text-3xl font-semibold tracking-tight">Your report. Your corrections. Your confirmations.</h2>
        <ul className="mt-5 space-y-4 text-sm text-muted-foreground">
          {[
            ["Review before publishing", "Every AI-generated observation is shown as a draft. You can correct category, severity and wording before confirming."],
            ["Private raw media", "Original uploads stay private. Public evidence requires a separate moderation approval step."],
            ["One confirmation per issue", "Confirmations are idempotent and never counted twice for the same account."],
            ["Explicit demo labelling", "Synthetic demo records never masquerade as real government activity."],
          ].map(([title, body]) => (
            <li key={title} className="rounded-2xl border border-border/70 bg-white/70 p-4">
              <p className="font-semibold text-foreground">{title}</p>
              <p className="mt-1 leading-relaxed">{body}</p>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
