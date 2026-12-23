import { useEffect, useState } from 'react'
import { ErrorBoundary } from '@/ErrorBoundary'
import { AuditPage } from '@/pages/AuditPage'
import { CasePage } from '@/pages/CasePage'
import { QueuePage } from '@/pages/QueuePage'
import { WhatIfPage } from '@/pages/WhatIfPage'

const PAGES = { audit: <AuditPage />, 'what-if': <WhatIfPage /> }

/** Four pages chosen by the part of the address after "#", which needs no routing library. */
export default function App() {
  const [route, setRoute] = useState(window.location.hash.slice(1))
  useEffect(() => {
    const update = () => setRoute(window.location.hash.slice(1))
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])

  const caseId = route.startsWith('case/') ? route.slice('case/'.length) : null
  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-6 px-6 py-4">
          <span className="text-lg font-semibold">ClearAuth</span>
          <nav className="flex gap-4 text-sm">
            <a className="hover:underline" href="#">
              Queue
            </a>
            <a className="hover:underline" href="#what-if">
              What if?
            </a>
            <a className="hover:underline" href="#audit">
              Audit trail
            </a>
          </nav>
          <span className="ml-auto text-sm text-muted-foreground">Demo. Synthetic data only.</span>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-8">
        {/* The key starts each page fresh, so an old error or old data never stays on screen. */}
        <ErrorBoundary key={route}>
          {caseId ? <CasePage id={caseId} /> : (PAGES[route] ?? <QueuePage />)}
        </ErrorBoundary>
      </main>
    </div>
  )
}
