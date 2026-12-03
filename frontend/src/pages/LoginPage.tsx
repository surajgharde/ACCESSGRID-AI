import { type FormEvent, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import { errorDetails, errorMessage } from "@/services/api";
import { Alert } from "@/components/ui/Feedback";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Field, Input } from "@/components/ui/Field";

export default function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [details, setDetails] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const redirect = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname ?? "/dashboard";

  if (user) return <Navigate to={redirect} replace />;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setDetails([]);
    try {
      await login(email, password);
      navigate(redirect, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      setDetails(errorDetails(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto grid max-w-5xl gap-8 py-6 lg:grid-cols-[1fr_420px] lg:items-center">
      <div className="hidden lg:block">
        <p className="label text-primary">Citizen &amp; municipal access</p>
        <h1 className="mt-3 font-display text-4xl font-semibold tracking-tight">Sign in to keep the record moving.</h1>
        <p className="mt-4 max-w-md text-sm leading-relaxed text-muted-foreground">
          Citizens can track reports, confirm public issues and plan accessible routes. Municipal teams use the same
          evidence trail with department and jurisdiction isolation.
        </p>
        <div className="mt-6 rounded-2xl border border-border/70 bg-white/70 p-4 text-sm text-muted-foreground">
          <p className="font-semibold text-foreground">Demo environment</p>
          <p className="mt-1">
            Demo accounts, when seeded, are fictional and marked DEMO. Credentials are controlled by the deployment
            environment and are never committed to source control.
          </p>
        </div>
      </div>

      <Card>
        <p className="label text-primary">Welcome back</p>
        <h2 className="mt-1 font-display text-2xl font-semibold">Sign in</h2>
        <form className="mt-5 space-y-4" onSubmit={submit}>
          {error ? (
            <Alert tone="error" title={error}>
              {details.length ? <span>{details.join(" · ")}</span> : null}
            </Alert>
          ) : null}
          <Field label="Email">
            <Input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
          </Field>
          <Field label="Password">
            <Input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </Field>
          <Button type="submit" className="w-full" loading={busy}>
            Sign in
          </Button>
        </form>
        <p className="mt-4 text-center text-sm text-muted-foreground">
          New here?{" "}
          <Link to="/register" className="link">
            Create a citizen account
          </Link>
        </p>
      </Card>
    </div>
  );
}
