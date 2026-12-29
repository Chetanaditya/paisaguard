import { useState } from 'react'
import { useReviews } from './ReviewProvider'
import type { Service } from './reviewState'

export function ClearReview({ service, label, onConfirmed }: {
  service: Service | 'all'
  label: string
  onConfirmed?: () => void
}) {
  const { clear } = useReviews()
  const [open, setOpen] = useState(false)
  const all = service === 'all'
  return <>
    <button type="button" className="min-h-11 cursor-pointer text-sm font-semibold text-primary hover:underline"
      onClick={() => setOpen(true)}>{label}</button>
    {open && <dialog ref={node => { if (node && !node.open) node.showModal() }}
      onClose={() => setOpen(false)} aria-labelledby={'clear-' + service}
      className="m-auto w-[min(28rem,92vw)] rounded-lg bg-surface p-6 text-foreground shadow-lg backdrop:bg-primary/45">
      <h2 className="text-lg font-semibold text-primary" id={'clear-' + service}>
        {all ? 'Clear all financial reviews?' : 'Clear this review?'}
      </h2>
      <p className="mt-3">{all ? 'This removes your current offer, bill and subscription reviews from this browser session.' :
        'Your analysis, corrections and associated preferences will be removed from this browser session.'}</p>
      <p className="mt-2 text-sm">Processing already underway can still finish. Document caches are retained.</p>
      <form method="dialog" className="mt-5 flex justify-end gap-5">
        <button className="min-h-11 cursor-pointer font-semibold text-primary">Cancel</button>
        <button type="button" className="min-h-11 cursor-pointer rounded-sm bg-primary px-5 font-semibold text-white"
          onClick={event => {
            event.currentTarget.closest('dialog')?.close()
            setOpen(false)
            clear(service)
            onConfirmed?.()
            document.getElementById('main-content')?.focus()
          }}>Clear</button>
      </form>
    </dialog>}
  </>
}
