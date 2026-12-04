import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { announce, focusHeading } from './a11y'
import { api, useAction, useApi } from './api'
import { isPoint, pointGeo } from './map-view'
import {
  ActionLink,
  Badge,
  Button,
  Demo,
  Empty,
  Feedback,
  Form,
  PageTitle,
  QueryState,
  RecordView,
  Spinner,
  confirmAction,
  options,
  str,
} from './ui'
import {
  severities,
  type DraftEnvelope,
  type Duplicate,
  type GeoPoint,
  type Report,
} from './types'

const MapView = lazy(() => import('./map-view'))
const PROCESSING = ['SUBMITTED', 'AI_PROCESSING']
// Each wizard stage replaces the whole panel, so the change has to be announced.
const STAGE_LABELS: Record<string, string> = {
  describe: 'Step 1 of 3. Describe the barrier.',
  analysing: 'Step 2 of 3. Analysing your report.',
  failed: 'Analysis unsuccessful.',
  review: 'Step 3 of 3. Review the AI draft.',
  status: 'Report status updated.',
}
const MAX_BYTES = 25 * 1024 * 1024
const CATEGORY_OPTIONS = options([
  'ROAD',
  'PEDESTRIAN',
  'SANITATION',
  'WATER_AND_DRAINAGE',
  'PUBLIC_INFRASTRUCTURE',
  'OTHER',
])

function ReportEditor({ report, onCreated }: { report?: Report; onCreated: (id: string) => void }) {
  const [point, setPoint] = useState<GeoPoint | undefined>(report?.location ?? undefined)
  const [consent, setConsent] = useState(Boolean(report?.gps_consent))
  const [locating, setLocating] = useState(false)
  const [error, setError] = useState<unknown>()
  const [pending, setPending] = useState(false)
  const [stage, setStage] = useState('')
  const [reportId, setReportId] = useState(report?.id)
  const [queue, setQueue] = useState<File[]>([])
  const [resume, setResume] = useState(false)
  const [uploaded, setUploaded] = useState(report?.media?.length ?? 0)
  const client = useQueryClient()

  function locate() {
    if (!consent) return
    setError(null)
    if (!navigator.geolocation) {
      setError(new Error('Device location is unavailable. Select a map point or enter an address.'))
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      value => {
        setPoint({ lat: value.coords.latitude, lon: value.coords.longitude })
        setLocating(false)
      },
      () => {
        setLocating(false)
        setError(new Error('Could not obtain device location. Select a map point or enter an address.'))
      },
      { timeout: 10_000 },
    )
  }

  async function uploadAndSubmit(id: string, files: File[]) {
    let index = 0
    for (const file of files) {
      setStage(`Uploading ${file.name}…`)
      const body = new FormData()
      body.append('file', file)
      await api(`/reports/${encodeURIComponent(id)}/media`, { method: 'POST', body })
      index += 1
      setQueue(files.slice(index))
      setUploaded(value => value + 1)
    }
    setStage('Submitting report…')
    await api(`/reports/${encodeURIComponent(id)}/submit`, { method: 'POST' })
    await client.invalidateQueries({
      predicate: query => query.queryKey[0] === 'api' && String(query.queryKey[1]).startsWith('/reports'),
    })
    onCreated(id)
  }

  async function start(data: FormData) {
    if (pending) return
    setError(null)
    const description = str(data, 'description')
    const address = str(data, 'address_text')
    const files = data
      .getAll('file')
      .filter((file): file is File => file instanceof File && Boolean(file.name))
    if (!description || (!address && !point)) {
      setError(new Error('Describe the issue and enter an address or select a point.'))
      return
    }
    if (
      files.length + uploaded > 6 ||
      files.some(file => !file.size || file.size > MAX_BYTES || !/^(image|video|audio)\//.test(file.type))
    ) {
      setError(new Error('Upload up to six image, video, or audio files, each no larger than 25 MB.'))
      return
    }
    setPending(true)
    try {
      setStage('Saving draft…')
      const body = {
        description,
        address_text: address || undefined,
        language: str(data, 'language'),
        location: point,
        gps_consent: consent,
      }
      let id = reportId
      if (id) {
        await api(`/reports/${encodeURIComponent(id)}`, { method: 'PATCH', body })
      } else {
        const created = await api<Report>('/reports', { method: 'POST', body })
        id = created.id
        setReportId(id)
      }
      setQueue(files)
      setResume(true)
      await uploadAndSubmit(id, files)
    } catch (caught) {
      setError(caught)
    } finally {
      setPending(false)
      setStage('')
    }
  }

  async function retry() {
    if (!reportId || pending) return
    setError(null)
    setPending(true)
    try {
      await uploadAndSubmit(reportId, queue)
    } catch (caught) {
      setError(caught)
    } finally {
      setPending(false)
      setStage('')
    }
  }

  return (
    <section className="split">
      <div className="panel stack">
        <h2>1. Describe the barrier</h2>
        <Feedback>Raw uploads remain private until moderation approves publication.</Feedback>
        <Form
          fields={[
            { name: 'description', label: 'What happened?', type: 'textarea', required: true, defaultValue: report?.description ?? undefined },
            { name: 'address_text', label: 'Address or landmark', defaultValue: report?.address_text ?? undefined },
            {
              name: 'language',
              label: 'Report language',
              required: true,
              defaultValue: report?.language ?? 'en',
              options: [
                { value: 'en', label: 'English' },
                { value: 'mr', label: 'Marathi' },
                { value: 'hi', label: 'Hindi' },
              ],
            },
            {
              name: 'file',
              label: 'Evidence files (optional)',
              type: 'file',
              accept: 'image/*,video/*,audio/*',
              multiple: true,
              help: 'Maximum six files, up to 25 MB each.',
            },
          ]}
          submit="Submit for AI review"
          pending={pending}
          disabled={resume}
          error={error}
          onSubmit={data => void start(data)}
        >
          {uploaded > 0 && <p>{uploaded} media file(s) saved privately.</p>}
          {stage && <Spinner>{stage}</Spinner>}
        </Form>
        {resume && !pending && Boolean(error) && (
          <div className="actions">
            <Button onClick={() => void retry()}>Resume upload or submission</Button>
            <Button
              variant="outline"
              onClick={() => {
                setResume(false)
                setQueue([])
                setError(null)
              }}
            >
              Change remaining files
            </Button>
          </div>
        )}
      </div>
      <div className="panel stack">
        <h2>Pin the location</h2>
        <p>The model does not infer GPS coordinates from a photograph.</p>
        <label className="check">
          <input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} />
          I consent to using my device location.
        </label>
        <div>
          <Button variant="outline" disabled={!consent || locating} onClick={locate}>
            {locating ? 'Locating…' : 'Use my location'}
          </Button>
        </div>
        <p>
          {isPoint(point)
            ? `${point.lat.toFixed(5)}, ${point.lon.toFixed(5)}`
            : 'Select a point on the map, or use the address field.'}
        </p>
        <Suspense fallback={<Spinner>Loading map…</Spinner>}>
          <MapView
            compact
            onMapClick={setPoint}
            points={point ? pointGeo([{ id: 'report', location: point }]) : undefined}
          />
        </Suspense>
      </div>
    </section>
  )
}

function DraftReview({ report }: { report: Report }) {
  const base = `/reports/${encodeURIComponent(report.id)}`
  const envelope = useApi<DraftEnvelope>(`${base}/draft`)
  const patch = useAction([`${base}/draft`])
  const confirm = useAction([base, '/reports/me'])
  const [selected, setSelected] = useState('')
  const [choice, setChoice] = useState<'new' | 'duplicate' | 'withdraw' | null>(null)
  const [dirty, setDirty] = useState(false)

  const analysis = envelope.data?.draft
  const duplicates: Duplicate[] = envelope.data?.duplicate_candidates ?? report.duplicate_candidates ?? []
  const mode = report.latest_analysis?.mode ?? envelope.data?.mode ?? undefined
  const primaryIndex = analysis?.primary_observation_index ?? 0
  const primary = analysis?.observations?.[primaryIndex]

  return (
    <section className="panel stack">
      <h2>3. Review the AI draft</h2>
      <Feedback>
        AI-generated observations are unverified. Review and correct them. Confidence is qualitative, not a calibrated
        probability.
      </Feedback>
      {mode && (
        <div className="actions">
          <Badge value={mode} />
          <Demo value={/demo|test/i.test(mode)} />
        </div>
      )}
      <QueryState query={envelope} empty={!analysis?.observations?.length}>
        {envelope.data?.disclaimers?.map(disclaimer => <p key={disclaimer}>{disclaimer}</p>)}
        {analysis?.uncertainty_summary && <p>{analysis.uncertainty_summary}</p>}
        {analysis?.observations.map((item, index) => (
          <article className="panel stack" key={`${item.subcategory}-${index}`}>
            <div className="actions">
              <Badge value={item.severity || 'UNKNOWN'} />
              <span>
                Confidence: <strong>{item.confidence}</strong>
              </span>
            </div>
            <h3>{item.title}</h3>
            <p>{item.description}</p>
            <RecordView
              data={{
                category: item.category,
                subcategory: item.subcategory,
                visible_evidence: item.visible_evidence,
                uncertainty: item.uncertainty_notes,
                missing_information: item.missing_information,
                severity_rationale: item.severity_rationale,
                requires_human_review: item.requires_human_review,
              }}
            />
          </article>
        ))}

        {primary && (
          <div onChange={() => setDirty(true)}>
            <Form
              key={`${primary.title}-${primary.description}-${analysis?.observations?.length ?? 0}`}
              fields={[
                { name: 'title', label: 'Title', required: true, defaultValue: primary.title },
                { name: 'description', label: 'Description', type: 'textarea', required: true, defaultValue: primary.description },
                { name: 'severity', label: 'Severity', required: true, options: options(severities), defaultValue: primary.severity },
                { name: 'category', label: 'Category', required: true, options: CATEGORY_OPTIONS, defaultValue: primary.category },
                { name: 'subcategory', label: 'Subcategory', defaultValue: primary.subcategory },
              ]}
              submit="Save corrections"
              pending={patch.isPending}
              error={patch.error}
              onSubmit={data =>
                patch.mutate(
                  {
                    path: `${base}/draft`,
                    method: 'PATCH',
                    body: {
                      observations: [
                        {
                          index: primaryIndex,
                          title: str(data, 'title'),
                          description: str(data, 'description'),
                          severity: str(data, 'severity'),
                          category: str(data, 'category'),
                          subcategory: str(data, 'subcategory'),
                        },
                      ],
                    },
                  },
                  { onSuccess: () => setDirty(false) },
                )
              }
            />
            {patch.isSuccess && <Feedback>Corrections saved.</Feedback>}
          </div>
        )}
      </QueryState>

      <h3>Possible duplicates</h3>
      <fieldset className="stack">
        <legend>Select one existing issue, or create a separate report</legend>
        <label className="check">
          <input type="radio" name="duplicate" checked={!selected} onChange={() => setSelected('')} />
          Separate report
        </label>
        {duplicates.map(item => (
          <div key={item.issue_id}>
            <label className="check">
              <input
                type="radio"
                name="duplicate"
                checked={selected === item.issue_id}
                onChange={() => setSelected(item.issue_id)}
              />
              {item.public_reference} · {item.title}
            </label>
            <p>
              {item.distance_m != null ? `${item.distance_m} m away · ` : ''}
              {item.similarity_score != null ? `Similarity score: ${item.similarity_score}` : ''}
            </p>
            <p>{item.reasons?.join('; ')}</p>
          </div>
        ))}
        {!duplicates.length && <p className="muted">No sufficiently similar public issue was returned.</p>}
      </fieldset>

      {confirm.error && <Feedback error={confirm.error} />}
      {confirm.isSuccess ? (
        <Feedback>
          {choice === 'duplicate'
            ? 'Evidence linked to the existing issue.'
            : choice === 'withdraw'
              ? 'The report was withdrawn.'
              : 'Report sent for moderation and not public yet.'}
        </Feedback>
      ) : (
        <>
          <div>
            <Button
              disabled={!analysis?.observations?.length || dirty || patch.isPending || confirm.isPending}
              onClick={() =>
                confirmAction('Send the reviewed report to moderation or link evidence to the selected issue?', () => {
                  setChoice(selected ? 'duplicate' : 'new')
                  confirm.mutate({
                    path: `${base}/confirm`,
                    body: { accept: true, duplicate_issue_id: selected || undefined },
                  })
                })
              }
            >
              {confirm.isPending ? 'Working…' : selected ? 'Link as evidence' : 'Confirm and send to moderation'}
            </Button>
          </div>
          <details>
            <summary>Withdraw report</summary>
            <Form
              fields={[{ name: 'note', label: 'Reason for withdrawal', type: 'textarea', required: true }]}
              submit="Withdraw report"
              pending={confirm.isPending}
              variant="danger"
              onSubmit={data =>
                confirmAction('Withdraw this report? It will not be submitted for moderation.', () => {
                  setChoice('withdraw')
                  confirm.mutate({ path: `${base}/confirm`, body: { accept: false, note: str(data, 'note') } })
                })
              }
            />
          </details>
        </>
      )}
    </section>
  )
}

export default function ReportWizard() {
  const [params, set] = useSearchParams()
  const id = params.get('id') || ''
  const path = `/reports/${encodeURIComponent(id)}`
  const query = useApi<Report>(path, Boolean(id))
  const action = useAction([path, '/reports/me'])
  const report = query.data
  const status = report?.status
  const polling = Boolean(status && PROCESSING.includes(status))
  const { refetch } = query

  useEffect(() => {
    if (!polling) return
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void refetch()
    }, 2_500)
    return () => window.clearInterval(timer)
  }, [polling, refetch])

  const stage = !id || status === 'DRAFT' ? 'describe'
    : polling ? 'analysing'
    : status === 'AI_FAILED' ? 'failed'
    : status === 'PENDING_CITIZEN_CONFIRMATION' ? 'review'
    : status ? 'status'
    : null
  const announced = useRef<string | null>(null)
  useEffect(() => {
    if (!stage || announced.current === stage) return
    const first = announced.current === null
    announced.current = stage
    if (first) return
    announce(STAGE_LABELS[stage])
    focusHeading('main h2')
  }, [stage])

  const onCreated = (next: string) => {
    if (id === next) void refetch()
    else set({ id: next })
  }

  return (
    <main id="main" className="page">
      <PageTitle
        tag="CITIZEN REPORTING"
        title="Report a street barrier"
        action={<ActionLink to="/dashboard">My reports</ActionLink>}
      >
        Document what you observed. You decide what the AI draft should say.
      </PageTitle>
      {!id ? (
        <ReportEditor onCreated={onCreated} />
      ) : (
        <QueryState query={query}>
          {report && (
            <>
              <div className="actions">
                <Badge value={report.status} />
                <Demo value={report.is_demo} />
              </div>
              {status === 'DRAFT' ? (
                <ReportEditor key={id} report={report} onCreated={onCreated} />
              ) : polling ? (
                <section className="panel stack">
                  <h2>2. Analysing your report</h2>
                  <Spinner>Waiting for analysis. You can leave and return from My Reports.</Spinner>
                </section>
              ) : status === 'AI_FAILED' ? (
                <section className="panel stack">
                  <h2>Analysis unsuccessful</h2>
                  <Feedback
                    error={
                      new Error(
                        [report.latest_analysis?.error_code, report.latest_analysis?.error_message]
                          .filter(Boolean)
                          .join(': ') || 'Analysis failed.',
                      )
                    }
                  />
                  {action.error && <Feedback error={action.error} />}
                  <div>
                    <Button disabled={action.isPending} onClick={() => action.mutate({ path: `${path}/analyze` })}>
                      {action.isPending ? 'Retrying…' : 'Retry analysis'}
                    </Button>
                  </div>
                </section>
              ) : status === 'PENDING_CITIZEN_CONFIRMATION' ? (
                <DraftReview key={id} report={report} />
              ) : (
                <section className="panel stack">
                  <h2>Report status</h2>
                  <p>
                    {status === 'PENDING_REVIEW'
                      ? 'Awaiting moderation. This report is not public.'
                      : status === 'CONSOLIDATED'
                        ? 'The report was consolidated with an existing issue.'
                        : status === 'REJECTED'
                          ? 'This report is not approved for publication.'
                          : 'Check your dashboard for updates.'}
                  </p>
                  <div>
                    <ActionLink to="/dashboard">Back to dashboard</ActionLink>
                  </div>
                </section>
              )}
            </>
          )}
        </QueryState>
      )}
      {id && !query.isPending && !query.error && !report && <Empty>No report returned.</Empty>}
    </main>
  )
}
