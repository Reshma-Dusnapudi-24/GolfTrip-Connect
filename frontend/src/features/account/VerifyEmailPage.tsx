import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { useAuthStore } from '../auth/store/auth.store'
import { api, useAction } from '../../lib/api'
import { Loading, Notice, Problem } from '../../ui'

export default function VerifyEmailPage() {
  // The token sits after #, so it never reaches server logs.
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token'))
  const user = useAuthStore((s) => s.user)
  const verify = useAction(() => api.post('/api/auth/verify-email', { token: token }), null)
  const resend = useAction(() => api.post('/api/auth/verify-email/resend'), null)
  const { mutate } = verify
  const sent = useRef(false)
  useEffect(() => {
    if (!token || sent.current) return
    sent.current = true
    window.history.replaceState(null, '', '/verify-email')
    mutate()
  }, [mutate, token])
  return (
    <main className="mx-auto max-w-lg space-y-5 px-4 py-16">
      <h1 className="text-4xl">Confirm your email</h1>
      {verify.isPending && <Loading label="Checking your link" />}
      {verify.isSuccess && <Notice tone="good">Your email is confirmed.</Notice>}
      <Problem error={verify.error ?? resend.error} />
      {resend.isSuccess && <Notice tone="good">A new link is on its way.</Notice>}
      {!token && !resend.isSuccess && <p>Open the link in the message we sent you.</p>}
      <div className="flex flex-wrap gap-3">
        <Link to="/dashboard" className="btn">Continue</Link>
        {user && !verify.isSuccess && <button type="button" className="btn-quiet" onClick={() => resend.mutate()} disabled={resend.isPending}>Send a new link</button>}
      </div>
    </main>
  )
}
