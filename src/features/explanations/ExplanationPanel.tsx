import { useId, useLayoutEffect, useRef, useState } from 'react'
import { ApiRequestError } from '../../api'
import type { Service } from '../reviews/reviewState'
import { explanationRequest, isExplanationLanguage, type Explanation } from './api'

const copy = {
  'en-IN': {
    title: 'Explain this result', language: 'Language', explain: 'Show explanation',
    availability: 'Explanations and audio are available in English and Telugu.',
    listen: 'Listen', stop: 'Stop', retry: 'Try again', writing: 'Preparing your explanation…',
    loading: 'Preparing audio…', playing: 'Playing explanation.',
    ready: 'Audio is ready. Press Listen to play it.',
    unavailable: 'Explanations are unavailable for this review.',
    expired: 'This review has expired or is unavailable. Start a new review to get an explanation.',
    service: 'This language service is unavailable. Try again or choose English.',
    speech: 'Read-aloud is unavailable. You can still read the explanation.',
    limit: 'Too many requests. Wait a moment and try again.',
    refresh: 'Show the explanation again before listening.',
    textError: 'Could not load the explanation. Try again or choose another language.',
    audioError: 'Could not play the explanation. Try again.',
  },
  'te-IN': {
    title: 'ఈ ఫలితాన్ని వివరించండి', language: 'భాష', explain: 'వివరణ చూపించు',
    availability: 'వివరణలు, ఆడియో ఆంగ్లం మరియు తెలుగు భాషల్లో అందుబాటులో ఉన్నాయి.',
    listen: 'వినండి', stop: 'ఆపండి', retry: 'మళ్లీ ప్రయత్నించండి', writing: 'వివరణ సిద్ధమవుతోంది…',
    loading: 'ఆడియో సిద్ధమవుతోంది…', playing: 'వివరణ వినిపిస్తోంది.',
    ready: 'ఆడియో సిద్ధంగా ఉంది. వినడానికి “వినండి” నొక్కండి.',
    unavailable: 'ఈ సమీక్షకు వివరణ అందుబాటులో లేదు.',
    expired: 'ఈ సమీక్ష గడువు ముగిసింది లేదా అందుబాటులో లేదు. వివరణ కోసం కొత్త సమీక్షను ప్రారంభించండి.',
    service: 'ఈ భాషా సేవ అందుబాటులో లేదు. మళ్లీ ప్రయత్నించండి లేదా ఆంగ్లాన్ని ఎంచుకోండి.',
    speech: 'చదివి వినిపించే సేవ అందుబాటులో లేదు. మీరు వివరణను చదవవచ్చు.',
    limit: 'చాలా అభ్యర్థనలు వచ్చాయి. కాసేపు ఆగి మళ్లీ ప్రయత్నించండి.',
    refresh: 'వినడానికి ముందు వివరణను మళ్లీ చూపించండి.',
    textError: 'వివరణను పొందలేకపోయాం. మళ్లీ ప్రయత్నించండి లేదా మరో భాషను ఎంచుకోండి.',
    audioError: 'వివరణను వినిపించలేకపోయాం. మళ్లీ ప్రయత్నించండి.',
  },
}

type Operation = 'explain' | 'listen'
type Activity = Operation | 'playing' | 'ready' | null
type ErrorKey = 'expired' | 'service' | 'speech' | 'limit' | 'refresh' | 'textError' | 'audioError'
const buttonClass = 'min-h-11 rounded-sm border border-primary px-4 font-semibold text-primary aria-disabled:opacity-50'

export function ExplanationPanel({ service, revision, suspended = false }: {
  service: Service; revision?: string; suspended?: boolean
}) {
  const title = useId()
  const availability = useId()
  const [selection, setSelection] = useState('en-IN')
  const language = isExplanationLanguage(selection) ? selection : 'en-IN'
  const [result, setResult] = useState<Explanation | null>(null)
  const [activity, setActivity] = useState<Activity>(null)
  const [failure, setFailure] = useState<{ operation: Operation; message: ErrorKey } | null>(null)
  const request = useRef<AbortController | null>(null)
  const media = useRef<{ audio: HTMLAudioElement; url: string } | null>(null)
  const labels = copy[language]

  function disposeAudio() {
    const clip = media.current
    if (!clip) return
    media.current = null
    clip.audio.pause()
    clip.audio.removeAttribute('src')
    clip.audio.load()
    URL.revokeObjectURL(clip.url)
  }

  function cancel() {
    const pending = request.current
    request.current = null
    pending?.abort()
    disposeAudio()
  }

  useLayoutEffect(() => cancel, [])

  function changeLanguage(next: string) {
    cancel()
    setSelection(isExplanationLanguage(next) ? next : 'en-IN')
    setResult(null)
    setActivity(null)
    setFailure(null)
  }

  useLayoutEffect(() => {
    if (selection !== language) changeLanguage(language)
  }, [selection, language])

  async function play(clip: NonNullable<typeof media.current>) {
    setActivity('playing')
    try {
      await clip.audio.play()
    } catch (error) {
      if (media.current !== clip) return
      if (error instanceof DOMException && error.name === 'NotAllowedError') {
        setActivity('ready')
      } else {
        disposeAudio()
        setActivity(null)
        setFailure({ operation: 'listen', message: 'audioError' })
      }
    }
  }

  async function run(operation: Operation) {
    if (selection !== language || !revision || suspended || request.current || activity === 'playing') return
    if (operation === 'listen' && (!result || failure?.message === 'refresh')) return
    setFailure(null)
    if (operation === 'listen' && media.current) {
      await play(media.current)
      return
    }
    const controller = new AbortController()
    request.current = controller
    setActivity(operation)
    try {
      const data = await explanationRequest(service, revision, operation, controller, language, result?.text_id)
      if (request.current !== controller) return
      if (data instanceof Blob) {
        const audio = new Audio()
        const url = URL.createObjectURL(data)
        const clip = { audio, url }
        media.current = clip
        function finish(error: boolean) {
          if (media.current !== clip) return
          disposeAudio()
          setActivity(null)
          if (error) setFailure({ operation: 'listen', message: 'audioError' })
        }
        audio.onended = () => finish(false)
        audio.onerror = () => finish(true)
        audio.src = url
        void play(clip)
      } else if (data) {
        setResult(data)
        setActivity(null)
      }
    } catch (error) {
      if (request.current !== controller) return
      const code = error instanceof ApiRequestError ? error.code : ''
      let message: ErrorKey = operation === 'listen' ? 'audioError' : 'textError'
      if (['unknown_session', 'unknown_analysis', 'explanation_review_unavailable'].includes(code)) message = 'expired'
      else if (code === 'sarvam_not_configured') message = operation === 'listen' ? 'speech' : 'service'
      else if (error instanceof ApiRequestError && error.status === 429) message = 'limit'
      else if (code === 'explanation_required') message = 'refresh'
      setFailure({ operation, message })
      setActivity(null)
    } finally {
      if (request.current === controller) request.current = null
    }
  }

  const waiting = activity === 'explain' || activity === 'listen'
  const canStop = activity === 'listen' || activity === 'playing' || activity === 'ready'
  return <section aria-labelledby={title} lang={language}
    className="rounded-lg border border-border bg-surface p-4 sm:p-5">
    <h2 id={title} className="text-lg font-semibold text-primary">{labels.title}</h2>
    <p id={availability} className="mt-1 text-sm text-muted">{labels.availability}</p>
    <div className="mt-3 flex flex-wrap items-end gap-3">
      <label className="grid gap-1 text-sm font-medium">
        {labels.language}
        <select value={language} aria-describedby={availability} onChange={event => changeLanguage(event.target.value)}
          className="min-h-11 rounded-md border border-border bg-surface px-3 text-base">
          <option value="en-IN" lang="en-IN">English</option>
          <option value="te-IN" lang="te-IN">తెలుగు</option>
          <option value="hi-IN" lang="en-IN" disabled>Hindi — Coming soon</option>
        </select>
      </label>
      <button type="button" className={buttonClass}
        aria-disabled={!revision || suspended || waiting || canStop}
        onClick={() => { if (!canStop) void run('explain') }}>
        {failure?.operation === 'explain' ? labels.retry : labels.explain}
      </button>
    </div>
    {!revision && <p className="mt-3">{labels.unavailable}</p>}
    <div aria-live="polite">
      {result && <p className="mt-3 max-w-prose break-words leading-relaxed">{result.text}</p>}
    </div>
    {result && <div className="mt-3 flex flex-wrap gap-3">
      <button type="button" className={buttonClass}
        aria-disabled={waiting || activity === 'playing' || failure?.message === 'refresh'}
        onClick={() => void run('listen')}>
        {failure?.operation === 'listen' && failure.message !== 'refresh' ? labels.retry : labels.listen}
      </button>
      <button type="button" className={buttonClass} aria-disabled={!canStop}
        onClick={() => { if (canStop) { cancel(); setActivity(null) } }}>{labels.stop}</button>
    </div>}
    <p role="status" className={activity ? 'mt-3 text-sm' : 'sr-only'}>
      {activity === 'explain' && labels.writing}
      {activity === 'listen' && labels.loading}
      {activity === 'playing' && labels.playing}
      {activity === 'ready' && labels.ready}
    </p>
    {failure && <p role="alert" className="mt-3 text-sm text-foreground">{labels[failure.message]}</p>}
  </section>
}
