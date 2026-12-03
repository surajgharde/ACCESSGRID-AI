import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { apiFetch, errorMessage } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { Card, SectionTitle } from "@/components/ui/Card";
import { Alert, Pagination } from "@/components/ui/Feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/Field";
import { formatDate, titleCase } from "@/lib/utils";
import type { AuditLogOut, Department, KnowledgeDocumentOut, Officer, Page, UserAdminOut } from "@/types/api";

interface AuditLog {
  id: string;
  actor_user_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  created_at: string;
}

type Tab = "users" | "officers" | "knowledge" | "audit" | "system";

export default function AdminPage() {
  const { hasRole } = useAuth();
  const platform = hasRole("PLATFORM_ADMIN");
  const [tab, setTab] = useState<Tab>("users");
  const [page, setPage] = useState(1);
  const [role, setRole] = useState("");
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [officerForm, setOfficerForm] = useState({
    email: "",
    full_name: "",
    temporary_password: "",
    department_id: "",
    jurisdiction_id: "",
    role: "MUNICIPAL_OFFICER",
  });
  const [knowledgeForm, setKnowledgeForm] = useState({
    title: "",
    publisher: "",
    source_url: "",
    provenance: "SYNTHETIC_DEMO",
    is_demo: true,
  });
  const [knowledgeFile, setKnowledgeFile] = useState<File | null>(null);

  const users = useQuery({
    queryKey: ["admin-users", page, role],
    queryFn: () => apiFetch<Page<UserAdminOut>>("/admin/users", { query: { page, page_size: 20, role: role || undefined } }),
    enabled: platform && tab === "users",
  });
  const officers = useQuery({
    queryKey: ["admin-officers"],
    queryFn: () => apiFetch<Officer[]>("/admin/officers"),
    enabled: tab === "officers",
  });
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: () => apiFetch<Department[]>("/departments"),
    enabled: tab === "officers",
  });
  const audit = useQuery({
    queryKey: ["admin-audit", page],
    queryFn: () => apiFetch<Page<AuditLog>>("/admin/audit-logs", { query: { page, page_size: 30 } }),
    enabled: platform && tab === "audit",
  });
  const knowledge = useQuery({
    queryKey: ["admin-knowledge"],
    queryFn: () => apiFetch<Page<KnowledgeDocumentOut>>("/admin/knowledge/documents", { query: { page: 1, page_size: 20 } }),
    enabled: platform && tab === "knowledge",
  });
  const aiStatus = useQuery({
    queryKey: ["ai-status"],
    queryFn: () => apiFetch<Record<string, unknown>>("/ai/status"),
    enabled: tab === "system",
  });

  const createOfficer = useMutation({
    mutationFn: () =>
      apiFetch<Officer>("/admin/officers", {
        method: "POST",
        body: {
          ...officerForm,
          jurisdiction_id: officerForm.jurisdiction_id || undefined,
        },
      }),
    onSuccess: async () => {
      setNotice("Officer provisioned. A controlled temporary password was set by the administrator.");
      setOfficerForm({
        email: "",
        full_name: "",
        temporary_password: "",
        department_id: "",
        jurisdiction_id: "",
        role: "MUNICIPAL_OFFICER",
      });
      await queryClient.invalidateQueries({ queryKey: ["admin-officers"] });
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const uploadKnowledge = useMutation({
    mutationFn: async () => {
      if (!knowledgeFile) throw new Error("Select a PDF or UTF-8 text file.");
      const form = new FormData();
      form.append("file", knowledgeFile);
      form.append("title", knowledgeForm.title);
      form.append("publisher", knowledgeForm.publisher);
      form.append("source_url", knowledgeForm.source_url);
      form.append("provenance", knowledgeForm.provenance);
      form.append("is_demo", String(knowledgeForm.is_demo));
      return apiFetch<KnowledgeDocumentOut>("/admin/knowledge/documents", { method: "POST", body: form });
    },
    onSuccess: async (document) => {
      setNotice(`Ingested “${document.title}” into ${document.chunk_count} chunks.`);
      setKnowledgeFile(null);
      setKnowledgeForm({ title: "", publisher: "", source_url: "", provenance: "SYNTHETIC_DEMO", is_demo: true });
      await queryClient.invalidateQueries({ queryKey: ["admin-knowledge"] });
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const tabs: Array<[Tab, string]> = [
    ["users", "Users"],
    ["officers", "Officers"],
    ["knowledge", "Civic sources"],
    ["audit", "Audit log"],
    ["system", "System"],
  ];

  return (
    <div className="space-y-5">
      <SectionTitle
        eyebrow="Platform administration"
        title="Controlled access, moderation and configuration"
        description="No user can self-register as a government officer. Provisioning is explicit and audited. Knowledge ingestion requires a verifiable source URL."
      />

      <div className="flex flex-wrap gap-2">
        {tabs.map(([value, label]) => (
          <button
            key={value}
            onClick={() => {
              setTab(value);
              setPage(1);
              setError(null);
              setNotice(null);
            }}
            className={`rounded-xl px-3.5 py-2 text-sm font-semibold transition ${
              tab === value ? "bg-primary text-white" : "border border-border bg-white text-muted-foreground hover:text-foreground"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {error ? <Alert tone="error">{error}</Alert> : null}
      {notice ? <Alert tone="success">{notice}</Alert> : null}
      {!platform && (tab === "users" || tab === "audit" || tab === "knowledge") ? (
        <Alert tone="warning">These records require a platform administrator account.</Alert>
      ) : null}

      {tab === "users" && platform ? (
        <Card>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <h2 className="font-display text-lg font-semibold">Users</h2>
            <Select
              aria-label="Role filter"
              className="w-auto"
              value={role}
              onChange={(event) => {
                setRole(event.target.value);
                setPage(1);
              }}
            >
              <option value="">All roles</option>
              <option value="CITIZEN">Citizen</option>
              <option value="MUNICIPAL_OFFICER">Municipal officer</option>
              <option value="MUNICIPAL_ADMIN">Municipal admin</option>
              <option value="PLATFORM_ADMIN">Platform admin</option>
            </Select>
          </div>
          {users.isError ? <Alert tone="error" className="mt-3">{errorMessage(users.error)}</Alert> : null}
          <div className="mt-3 overflow-x-auto">
            <table className="data-table min-w-[760px]">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Roles</th>
                  <th>Status</th>
                  <th>Department scope</th>
                  <th>Last login</th>
                </tr>
              </thead>
              <tbody>
                {(users.data?.items ?? []).map((user) => (
                  <tr key={user.id}>
                    <td>
                      <p className="font-semibold">{user.full_name}</p>
                      <p className="text-xs text-muted-foreground">{user.email}</p>
                    </td>
                    <td className="text-xs">{user.roles.map(titleCase).join(", ")}</td>
                    <td>
                      <span className={`chip ${user.is_active ? "bg-emerald-50 text-emerald-800" : ""}`}>
                        {user.is_active ? "Active" : "Disabled"}
                      </span>
                      {user.is_demo ? <span className="chip ml-1">DEMO</span> : null}
                    </td>
                    <td className="text-xs text-muted-foreground">{user.department_id ?? "—"}</td>
                    <td className="text-xs text-muted-foreground">{formatDate(user.last_login_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {users.data ? (
            <Pagination page={users.data.pagination.page} totalPages={users.data.pagination.total_pages} onChange={setPage} />
          ) : null}
        </Card>
      ) : null}

      {tab === "officers" ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <h2 className="font-display text-lg font-semibold">Provision an officer</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Municipal admins can provision officers in their own city only. Platform admins can provision municipal
              officers or municipal admins.
            </p>
            <div className="mt-3 space-y-2">
              <Field label="Full name">
                <Input value={officerForm.full_name} onChange={(event) => setOfficerForm({ ...officerForm, full_name: event.target.value })} />
              </Field>
              <Field label="Email">
                <Input type="email" value={officerForm.email} onChange={(event) => setOfficerForm({ ...officerForm, email: event.target.value })} />
              </Field>
              <Field label="Temporary password" hint="Minimum 10 characters with upper/lower case and a number.">
                <Input
                  type="password"
                  value={officerForm.temporary_password}
                  onChange={(event) => setOfficerForm({ ...officerForm, temporary_password: event.target.value })}
                />
              </Field>
              <Field label="Department">
                <Select
                  value={officerForm.department_id}
                  onChange={(event) => setOfficerForm({ ...officerForm, department_id: event.target.value })}
                >
                  <option value="">Select department…</option>
                  {(departments.data ?? []).map((department) => (
                    <option key={department.id} value={department.id}>
                      {department.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Jurisdiction ID (optional)">
                <Input
                  value={officerForm.jurisdiction_id}
                  onChange={(event) => setOfficerForm({ ...officerForm, jurisdiction_id: event.target.value })}
                  placeholder="UUID"
                />
              </Field>
              {platform ? (
                <Field label="Role">
                  <Select value={officerForm.role} onChange={(event) => setOfficerForm({ ...officerForm, role: event.target.value })}>
                    <option value="MUNICIPAL_OFFICER">Municipal officer</option>
                    <option value="MUNICIPAL_ADMIN">Municipal admin</option>
                  </Select>
                </Field>
              ) : null}
              <Button
                className="w-full"
                loading={createOfficer.isPending}
                disabled={!officerForm.email || !officerForm.full_name || !officerForm.temporary_password || !officerForm.department_id}
                onClick={() => createOfficer.mutate()}
              >
                Provision officer
              </Button>
            </div>
          </Card>
          <Card>
            <h2 className="font-display text-lg font-semibold">Officers</h2>
            <div className="mt-3 space-y-2 text-sm">
              {(officers.data ?? []).map((officer) => (
                <div key={officer.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/70 p-2">
                  <div>
                    <p className="font-semibold">{officer.full_name}</p>
                    <p className="text-xs text-muted-foreground">{officer.email}</p>
                  </div>
                  <span className="chip">{officer.employee_code ?? "No code"}</span>
                </div>
              ))}
              {!officers.data?.length ? <p className="text-muted-foreground">No officers in scope.</p> : null}
            </div>
          </Card>
        </div>
      ) : null}

      {tab === "knowledge" && platform ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <h2 className="font-display text-lg font-semibold">Ingest a civic source</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Only documents with known provenance and a verifiable source URL. Synthetic demo material must be labelled
              as such.
            </p>
            <div className="mt-3 space-y-2">
              <Field label="Title">
                <Input value={knowledgeForm.title} onChange={(event) => setKnowledgeForm({ ...knowledgeForm, title: event.target.value })} />
              </Field>
              <Field label="Publisher">
                <Input value={knowledgeForm.publisher} onChange={(event) => setKnowledgeForm({ ...knowledgeForm, publisher: event.target.value })} />
              </Field>
              <Field label="Source URL">
                <Input type="url" value={knowledgeForm.source_url} onChange={(event) => setKnowledgeForm({ ...knowledgeForm, source_url: event.target.value })} />
              </Field>
              <Field label="Provenance">
                <Select value={knowledgeForm.provenance} onChange={(event) => setKnowledgeForm({ ...knowledgeForm, provenance: event.target.value })}>
                  <option value="OFFICIAL">Official</option>
                  <option value="VERIFIED">Verified third-party</option>
                  <option value="SYNTHETIC_DEMO">Synthetic demo</option>
                </Select>
              </Field>
              <Field label="Document (PDF or UTF-8 text)">
                <input
                  type="file"
                  accept=".pdf,.txt,text/plain,application/pdf"
                  className="block w-full text-sm file:mr-2 file:rounded-lg file:border-0 file:bg-civic-50 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-civic-800"
                  onChange={(event) => setKnowledgeFile(event.target.files?.[0] ?? null)}
                />
              </Field>
              <Button
                className="w-full"
                loading={uploadKnowledge.isPending}
                disabled={!knowledgeFile || knowledgeForm.title.length < 3 || !knowledgeForm.source_url}
                onClick={() => uploadKnowledge.mutate()}
              >
                Ingest and embed
              </Button>
            </div>
          </Card>
          <Card>
            <h2 className="font-display text-lg font-semibold">Ingested documents</h2>
            <div className="mt-3 space-y-2 text-sm">
              {(knowledge.data?.items ?? []).map((document) => (
                <div key={document.id} className="rounded-lg border border-border/70 p-2">
                  <p className="font-semibold">{document.title}</p>
                  <p className="text-xs text-muted-foreground">
                    {document.publisher} · {document.provenance.replace(/_/g, " ")} · {document.chunk_count} chunks
                  </p>
                  <a href={document.source_url} target="_blank" rel="noreferrer" className="link text-xs">
                    Source ↗
                  </a>
                </div>
              ))}
              {!knowledge.data?.items.length ? <p className="text-muted-foreground">No sources ingested yet.</p> : null}
            </div>
          </Card>
        </div>
      ) : null}

      {tab === "audit" && platform ? (
        <Card>
          <h2 className="font-display text-lg font-semibold">Audit log</h2>
          <div className="mt-3 overflow-x-auto">
            <table className="data-table min-w-[760px]">
              <thead>
                <tr>
                  <th>When</th>
                  <th>Action</th>
                  <th>Entity</th>
                  <th>Actor</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {(audit.data?.items ?? []).map((entry) => (
                  <tr key={entry.id}>
                    <td className="whitespace-nowrap text-xs">{formatDate(entry.created_at)}</td>
                    <td className="text-xs font-semibold">{entry.action}</td>
                    <td className="text-xs">
                      {entry.entity_type}
                      <span className="block text-muted-foreground">{entry.entity_id ?? "—"}</span>
                    </td>
                    <td className="text-xs text-muted-foreground">{entry.actor_user_id ?? "SYSTEM"}</td>
                    <td className="max-w-[340px] text-xs text-muted-foreground">
                      <pre className="max-h-20 overflow-auto whitespace-pre-wrap font-sans">
                        {JSON.stringify(entry.after, null, 0)}
                      </pre>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {audit.data ? (
            <Pagination page={audit.data.pagination.page} totalPages={audit.data.pagination.total_pages} onChange={setPage} />
          ) : null}
        </Card>
      ) : null}

      {tab === "system" ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <h2 className="font-display text-lg font-semibold">AI gateway</h2>
            {aiStatus.isLoading ? <p className="mt-2 text-sm text-muted-foreground">Loading…</p> : null}
            {aiStatus.data ? (
              <div className="mt-3 space-y-1.5 text-sm">
                {Object.entries(aiStatus.data).map(([key, value]) => (
                  <div key={key} className="flex items-start justify-between gap-3 border-b border-border/50 py-1">
                    <span className="text-xs text-muted-foreground">{titleCase(key)}</span>
                    <span className="max-w-[60%] break-words text-right font-medium">
                      {typeof value === "object" ? JSON.stringify(value) : String(value)}
                    </span>
                  </div>
                ))}
              </div>
            ) : null}
          </Card>
          <Card>
            <h2 className="font-display text-lg font-semibold">Operational notes</h2>
            <ul className="mt-2 space-y-2 text-sm text-muted-foreground">
              <li>• Test/demo AI modes are deterministic fixtures and are rejected in production.</li>
              <li>• Real Gemini failures are surfaced, never silently replaced with fake output.</li>
              <li>• Raw media stays private until explicit moderation approval.</li>
              <li>• External government submission remains disabled until a verified channel is configured.</li>
              <li>• Service-level targets are internal and not legal deadlines.</li>
            </ul>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
