import { useRef, useState } from 'react'
import { ArrowRight, FileText, Files, UploadCloud, X } from 'lucide-react'
import type { Upload } from './types'
import type { BackendStatus } from '../../api'
import { safeText } from './format'

const mib = 1024 * 1024
const signatures: Record<string, string> = { pdf: '%PDF', png: '\x89PNG\r\n\x1a\n', jpg: '\xff\xd8\xff', jpeg: '\xff\xd8\xff', webp: 'RIFF' }

async function inspect(file: File) {
  const ext = file.name.split('.').pop()?.toLowerCase() || ''
  if (!file.name.includes('.') || !Object.hasOwn(signatures, ext)) throw Error('Choose a PDF, PNG, JPG or WebP file.')
  if (!file.size || file.size > 10 * mib) throw Error('Each file must be non-empty and at most 10 MiB.')
  const data = await file.arrayBuffer()
  const header = String.fromCharCode(...new Uint8Array(data.slice(0, 12)))
  if (!header.startsWith(signatures[ext]) || (ext === 'webp' && header.slice(8) !== 'WEBP'))
    throw Error('The contents do not match the file type.')
  const hash = await crypto.subtle.digest('SHA-256', data)
  return Array.from(new Uint8Array(hash), n => n.toString(16).padStart(2, '0')).join('')
}

interface Props {
  backendStatus: BackendStatus
  retryConnection: () => void
  files: Upload[]
  change: (files: Upload[]) => void
  submit: () => void
  busy: boolean
  resume: boolean
}

export function StatementUpload({ files, change, submit, busy, resume, backendStatus, retryConnection }: Props) {
  const [errors, setErrors] = useState<string[]>([])
  const [drag, setDrag] = useState(false)
  const [checking, setChecking] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const chooser = useRef<HTMLButtonElement>(null)
  const total = files.reduce((sum, f) => sum + f.file.size, 0)

  async function add(batch: File[]) {
    if (busy || checking || !batch.length) return
    setChecking(true)
    const next = [...files]
    let size = total
    const issues = []
    for (const file of batch) {
      if (next.length >= 12) { issues.push('You can select up to 12 statements.'); break }
      try {
        const hash = await inspect(file)
        if (next.some(f => f.hash === hash)) throw Error('Already selected.')
        if (size + file.size > 30 * mib) throw Error('The combined size cannot exceed 30 MiB.')
        next.push({ file, hash })
        size += file.size
      } catch (e) {
        const reason = e instanceof Error && e.constructor === Error ? e.message : 'Could not read this file.'
        issues.push(safeText(file.name) + ' — ' + reason)
      }
    }
    if (next.length !== files.length) change(next)
    setErrors(issues)
    setChecking(false)
  }

  function remove(next: Upload[]) {
    chooser.current?.focus()
    setErrors([])
    change(next)
  }

  return <fieldset className="panel statement-upload" aria-labelledby="statement-upload-title" disabled={busy || checking}>
    <div className="row">
      <h2 id="statement-upload-title">Upload statements</h2>
      <span className="file-count">{files.length} of 12 files</span>
    </div>
    <p>Add bank or credit card statements from one account. For a clearer picture, use at least three consecutive monthly statements.</p>
    <input hidden type="file" multiple ref={input} aria-label="Select statements" accept=".pdf,.png,.jpeg,.jpg,.webp"
      onChange={e => { void add(Array.from(e.target.files || [])); e.target.value = '' }} />
    <button ref={chooser} type="button" className={'dropzone' + (drag ? ' dragging' : '')}
      aria-labelledby="choose-statements" aria-describedby="statement-file-limits"
      onClick={() => input.current?.click()} onDragOver={e => { e.preventDefault(); setDrag(true) }}
      onDragLeave={() => setDrag(false)} onDrop={e => {
        e.preventDefault(); setDrag(false); void add(Array.from(e.dataTransfer.files))
      }}>
      <Files size={38} strokeWidth={1.5} aria-hidden />
      <strong>Drop statements here</strong>
      <span id="statement-file-limits">PDF, PNG, JPG or WebP · 10 MiB per file · 30 MiB total</span>
      <span className="outline-action" id="choose-statements"><UploadCloud size={18} aria-hidden />Choose files</span>
    </button>
    {errors.length > 0 && <div role="alert">{errors.map((error, i) => <p key={i}>{error}</p>)}</div>}
    {files.length > 0 && <ul className="selected-statements" role="list" aria-label="Selected statements">
      {files.map(({ file, hash }) => <li key={hash} className="file-line">
        <span className="file-icon"><FileText size={18} aria-hidden /></span>
        <div>
          <strong>{safeText(file.name)}</strong>
          <span>{file.size < mib ? Math.ceil(file.size / 1024) + ' KB' : (file.size / mib).toFixed(1) + ' MiB'}</span>
        </div>
        <button type="button" className="link remove-file" aria-label={'Remove ' + safeText(file.name)}
          onClick={() => remove(files.filter(item => item.hash !== hash))}><X size={18} aria-hidden /></button>
      </li>)}
    </ul>}
    {backendStatus !== 'connected' && <div className="row mt-4" role="status">
      {backendStatus === 'checking' ? 'Checking connection…' : <>
        <span className="text-warning">The backend is unavailable. You can select files while you reconnect.</span>
        <button type="button" className="link" onClick={retryConnection}>Retry connection</button>
      </>}
    </div>}
    <div className="upload-actions">
      {files.length > 0 && <button type="button" className="link" onClick={() => remove([])}>Clear all</button>}
      <button type="button" className="primary" disabled={!files.length || backendStatus !== 'connected'} onClick={submit}>
        {busy ? 'Reviewing statements…' : resume ? 'Resume analysis' : 'Review recurring payments'}<ArrowRight size={17} aria-hidden />
      </button>
    </div>
    <div className="upload-status" role="status">
      {checking ? 'Checking selected files…' : busy ? 'Reviewing statements. Please keep this page open.' :
        resume ? 'Resume to check the status of your statement review.' : ''}
    </div>
  </fieldset>
}
