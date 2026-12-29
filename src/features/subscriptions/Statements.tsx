import { useReview } from '../reviews/ReviewProvider'
import { displayDate, inr, safeText } from './format'
import type { DocumentResult, Statement, Transaction } from './types'

const statuses = { complete: 'Verified', partial: 'Needs review', failed: 'Processing interrupted', insufficient_evidence: 'Insufficient evidence' }

function explanation(text: string) {
  if (/unverified model/i.test(text)) return 'Unverified entries were left out.'
  if (/model extraction/i.test(text)) return 'Only entries verified against the statement are shown.'
  if (/document ai|missing pages/i.test(text)) return 'Some pages may be missing. Check the statement and upload a complete copy.'
  if (/limit|truncated/i.test(text)) return 'The statement could not be read in full. Try a shorter statement.'
  if (/upstream|sarvam/i.test(text)) return 'The statement could not be processed. Check the file before trying again.'
  return safeText(text)
}

export function Diagnostics({ docs, files, warnings }: {docs: DocumentResult[]; files: string[]; warnings: string[]}) {
  return <section className="panel">
    <h2>Statement checks</h2>
    {docs.map((d, i) => <div key={d.document_id} className="check-line">
      <div className="row"><strong>{safeText(files[i] || 'Statement ' + (i + 1))}</strong>
        <span className={d.status === 'complete' ? 'text-success' : 'text-warning'}>{statuses[d.status]}</span></div>
      <p>{d.extracted_count} transactions extracted · {d.verified_source_count} verified</p>
      {d.blocking_reasons.map((r, j) => <p key={j} className="text-error">{explanation(r)}</p>)}
      {d.warnings.filter(w => !d.blocking_reasons.includes(w)).map((w, j) => <p key={j}>{explanation(w)}</p>)}
      {!!d.discarded_model_count && <p>{d.discarded_model_count} unverified suggestions discarded.</p>}
    </div>)}
    {warnings.filter(w => !/^Statement \d+:/.test(w)).map((w, i) => <p key={i}>{explanation(w)}</p>)}
  </section>
}

// Convert statement table markup to text cells. No document elements or attributes are mounted.
function plain(text: string) {
  return safeText(text.replace(/<[^>]*>/g, ' ').replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&').replace(/&lt;/gi, '<').replace(/&gt;/gi, '>').replace(/&quot;/gi, '"').trim())
}

function EvidenceText({ text }: {text: string}) {
  const parts = text.split(/(<table\b[^>]*>[\s\S]*?<\/table\s*>)/gi)
  return <>{parts.map((part, i) => {
    const rows = Array.from(part.matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr\s*>/gi), r =>
      Array.from(r[1].matchAll(/<t[dh]\b[^>]*>([\s\S]*?)<\/t[dh]\s*>/gi), c => plain(c[1])))
    if (!rows.length || rows.some(r => !r.length)) return <p className="whitespace-pre-wrap" key={i}>{plain(part)}</p>
    return <div className="evidence-table" key={i} tabIndex={0} role="region" aria-label="Statement table">
      <table><tbody>{rows.map((row, j) => <tr key={j}>{row.map((value, k) => <td key={k}>{value}</td>)}</tr>)}</tbody></table>
    </div>
  })}</>
}

export function StatementEvidence({ docs, files }: {docs: DocumentResult[]; files: string[]}) {
  return <section className="panel">
    <h2>Original evidence</h2>
    {docs.map((doc, i) => <details key={doc.document_id}>
      <summary>{safeText(files[i] || 'Statement ' + (i + 1))}</summary>
      {!doc.evidence.length && <p>No original text available.</p>}
      {doc.evidence.map((b, j) => <div key={j} className="my-3">
        {b.page && <strong>Page {b.page} · Extract {j + 1}</strong>}
        <EvidenceText text={b.text} />
      </div>)}
    </details>)}
  </section>
}

interface Props {
  docs: DocumentResult[]
  save: (statements: Statement[]) => void
  busy: boolean
}

export function TransactionCorrections({ docs, save, busy }: Props) {
  const { current, update } = useReview('subscriptions')
  const draft = current.draft ?? docs.map(({ start, end, transactions }) => ({ start, end, transactions }))
  function edit(i: number, j: number, patch: Partial<Transaction>) {
    update(prev => {
      const base = prev.draft ?? docs.map(({ start, end, transactions }) => ({ start, end, transactions }))
      return { draft: base.map((s, index) => index === i ? {
        ...s, transactions: s.transactions.map((t, k) => k === j ? { ...t, ...patch } : t),
      } : s) }
    })
  }
  return <details className="panel">
    <summary id="transaction-corrections">Review and correct transactions</summary>
    <p>Edits update this review only. Your original statement text stays available below.</p>
    <form onSubmit={e => { e.preventDefault(); save(draft) }}>
      <fieldset disabled={busy}>
        {draft.map((s, i) => <div key={i}>
          <h3>{displayDate(s.start)} – {displayDate(s.end)}</h3>
          {s.transactions.map((t, j) => <details key={j}>
            <summary>{displayDate(t.date)} · {safeText(t.merchant)} · {inr(t.amount)} {t.direction}</summary>
            <p>Original entry · {safeText(t.excerpt)}</p>
            {t.corrections.map((c, k) => {
              if (c.field !== 'amount') return <p key={k}>You edited {c.field} from {safeText(c.original_value ?? 'unknown')}.</p>
              const next = t.corrections.slice(k + 1).find(change => change.field === 'amount')
              const saved = next ? next.original_value : docs[i].transactions[j].amount
              return <p key={k}>You changed this amount from {inr(c.original_value)} to {inr(saved)}.</p>
            })}
            <div className="grid gap-3 sm:grid-cols-2">
              <label>Merchant<input required value={t.merchant} onChange={e => edit(i,j,{merchant:e.target.value})} /></label>
              <label>Amount (₹)<input required inputMode="decimal" pattern="[0-9]+([.][0-9]{1,2})?" value={t.amount ?? ''} onChange={e => edit(i,j,{amount:e.target.value})} /></label>
              <label>Transaction date<input type="date" required value={t.date} min={s.start ?? undefined} max={s.end ?? undefined} onChange={e => edit(i,j,{date:e.target.value})} /></label>
              <label>Direction<select value={t.direction} onChange={e => edit(i,j,{direction:e.target.value as Transaction['direction']})}>
                <option value="debit">Debit</option><option value="credit">Credit</option>
              </select></label>
              <label>Reference<input value={t.reference ?? ''} onChange={e => edit(i,j,{reference:e.target.value || null})} /></label>
              <label>Payment method<input value={t.method ?? ''} onChange={e => edit(i,j,{method:e.target.value || null})} /></label>
            </div>
          </details>)}
        </div>)}
        <button className="primary mt-4">{busy ? 'Updating…' : 'Recalculate'}</button>
      </fieldset>
    </form>
  </details>
}
