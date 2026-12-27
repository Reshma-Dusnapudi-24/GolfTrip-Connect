import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { api, statusOf, useAction } from '../../lib/api'
import { Notice, Problem } from '../../ui'

export default function JoinPage() {
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token'))
  const navigate = useNavigate()
  const join = useAction(
    () => api.post<{ trip_id: string }>('/api/trips/invitations/redeem', { token: token }), null,
    (p) => navigate(`/trips/${p.trip_id}`, { replace: true }),
  )
  return (
    <main className="mx-auto max-w-lg space-y-5 px-4 py-16">
      <h1 className="text-4xl">You are invited</h1>
      {token ? (
        <>
          <p>Accept to see the trip. You decide whether you are coming afterwards.</p>
          <Problem error={join.error} />
          {statusOf(join.error) === 403 && <p>Use the account the invitation was sent to, and <Link className="link" to="/verify-email">confirm your email</Link> first. Then open the link again.</p>}
          <button type="button" className="btn" onClick={() => join.mutate()} disabled={join.isPending}>Accept invitation</button>
        </>
      ) : <Notice tone="warn">This invitation link is incomplete. Ask the organizer to send it again.</Notice>}
    </main>
  )
}
