import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Info, Link2 } from 'lucide-react'
import { t } from '../i18n'
import type { Why } from '../lib/care'
import { Dialog } from './ui'

/** A chip that explains, on tap, why something was flagged. */
export function WhyChip({ why }: { why: Why }) {
  const [open, setOpen] = useState(false)
  const Icon = why.kind === 'sideEffect' ? Link2 : Info
  return (
    <>
      <button className="chip chip--attention" onClick={() => setOpen(true)} aria-haspopup="dialog">
        <Icon size={15} aria-hidden="true" />
        {why.label}
      </button>
      {open && (
        <Dialog title={why.label} onClose={() => setOpen(false)}>
          <p>{why.body}</p>
          {why.kind === 'sideEffect' && <p className="meta">{t('why.source')}</p>}
          <div className="why-actions">
            {why.med && (
              <Link className="btn" to="/graph" onClick={() => setOpen(false)}>
                {t('why.seeGraph')}
              </Link>
            )}
            <button className="btn btn--ink" onClick={() => setOpen(false)} data-autofocus>
              {t('why.close')}
            </button>
          </div>
        </Dialog>
      )}
    </>
  )
}
