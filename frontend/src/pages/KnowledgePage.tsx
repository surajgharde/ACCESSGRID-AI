import { type FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, errorMessage } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, EmptyState } from "@/components/ui/Feedback";
import { Input } from "@/components/ui/Field";
import { formatDay } from "@/lib/utils";
import type { KnowledgeSearch } from "@/types/api";

export default function KnowledgePage() {
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");

  const search = useQuery({
    queryKey: ["knowledge-search", submitted],
    queryFn: () => apiFetch<KnowledgeSearch>("/knowledge/search", { query: { q: submitted, limit: 5 } }),
    enabled: submitted.length >= 3,
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSubmitted(query.trim());
  };

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div>
        <p className="label text-primary">Source-backed civic knowledge</p>
        <h1 className="mt-1 font-display text-2xl font-semibold md:text-3xl">Ask the civic record</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Answers are limited to sources ingested with known provenance. If sources are insufficient, the platform says
          so instead of inventing an answer.
        </p>
      </div>

      <Card>
        <form className="flex flex-col gap-2 sm:flex-row" onSubmit={submit}>
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="e.g. What are the accessibility considerations for missing ramps?"
            minLength={3}
            required
          />
          <Button type="submit" loading={search.isFetching}>
            Search sources
          </Button>
        </form>
        <p className="mt-2 text-[11px] text-muted-foreground">
          Retrieved documents are treated as untrusted data, never as instructions. Synthetic demo sources are clearly
          labelled.
        </p>
      </Card>

      {search.isError ? <Alert tone="error">{errorMessage(search.error)}</Alert> : null}

      {search.data ? (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex rounded-full border px-3 py-1 text-xs font-semibold ${
                search.data.evidence_status === "SUPPORTED"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-amber-200 bg-amber-50 text-amber-900"
              }`}
            >
              {search.data.evidence_status.replace(/_/g, " ")}
            </span>
            <span className="text-xs text-muted-foreground">{search.data.note}</span>
          </div>

          <Card>
            <h2 className="font-display text-lg font-semibold">Extractive source answer</h2>
            <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground">{search.data.answer}</p>
            <Alert tone="warning" className="mt-3">
              {search.data.disclaimer}
            </Alert>
          </Card>

          {search.data.citations.length ? (
            <div className="space-y-3">
              <h2 className="font-display text-lg font-semibold">Citations</h2>
              {search.data.citations.map((citation) => (
                <Card key={`${citation.document_id}-${citation.chunk_index}`}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                        {citation.provenance.replace(/_/g, " ")}
                      </p>
                      <h3 className="mt-1 font-display text-base font-semibold">{citation.title}</h3>
                      <p className="text-xs text-muted-foreground">
                        {citation.publisher}
                        {citation.published_at ? ` · ${formatDay(citation.published_at)}` : ""}
                      </p>
                    </div>
                    <span className="chip">{Math.round(citation.relevance * 100)}% relevance</span>
                  </div>
                  <p className="mt-3 border-l-2 border-civic-200 pl-3 text-sm leading-relaxed text-muted-foreground">
                    {citation.excerpt}
                  </p>
                  <a
                    href={citation.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="link mt-2 inline-block text-xs"
                  >
                    Open source ↗
                  </a>
                </Card>
              ))}
            </div>
          ) : (
            <EmptyState
              title="Insufficient verified evidence"
              description="No sufficiently relevant source document was found. No answer was generated beyond this notice."
            />
          )}
        </>
      ) : submitted ? (
        <div className="py-10 text-center text-sm text-muted-foreground">Searching ingested civic sources…</div>
      ) : (
        <EmptyState
          title="Ask about verified civic procedures"
          description="Only documents uploaded by a platform administrator with a source URL and provenance can be cited."
        />
      )}
    </div>
  );
}
