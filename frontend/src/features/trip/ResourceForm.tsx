import { useState } from 'react'

import { api, fieldProblems, useAction } from '../../lib/api'
import { myZone, optional, text, words, zonedToIso } from '../../lib/format'
import { Dialog, Form, Input, Select, Submit } from '../../ui'
import { useTrip } from './TripLayout'
import type { Resource } from './types'

/** The server enforces the same rules; these only say so before anything is sent. */
const ROOM_NUMBER = /^(?=[A-Za-z0-9-]*\d)[A-Za-z0-9]+(-[A-Za-z0-9]+)*$/
const BED_WORD = /\b(king|queen|double|twin|single|full|bed|bunk|sofa|sofabed|daybed|futon|cot|crib|rollaway|murphy|mattress)s?\b/i
const BEDS = ['1 king', '1 queen', '2 queens', '2 doubles', '2 twins', 'Bunk beds', '1 king + sofa bed']
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

/** Adds a room or ride, or corrects a saved room. */
export default function ResourceForm({ kind, room: saved, others, onClose }: { kind: 'room' | 'ride'; room?: Resource; others: Resource[]; onClose: () => void }) {
  const { base, id } = useTrip()
  const room = kind === 'room'
  const [place, setPlace] = useState(saved?.place ?? '')
  const [name, setName] = useState(saved?.name ?? '')
  const [capacity, setCapacity] = useState(saved ? String(saved.capacity) : '')
  const [choice, setChoice] = useState(!saved?.beds ? '' : BEDS.includes(saved.beds) ? saved.beds : 'Other')
  const [otherBeds, setOtherBeds] = useState(saved?.beds && !BEDS.includes(saved.beds) ? saved.beds : '')
  const [checked, setChecked] = useState(false)
  const beds = choice === 'Other' ? otherBeds.trim() : choice

  const errors: Record<string, string> = {}
  if (!/\p{L}/u.test(place)) errors.place = room ? 'Enter the property’s name' : 'Enter the route'
  if (!name.trim()) errors.name = room ? 'Enter the room number' : 'Enter the vehicle'
  else if (room && (name.trim().length > 20 || !ROOM_NUMBER.test(name.trim()))) errors.name = 'Enter a room number such as 101, A101 or A-101'
  else if (others.some((o) => o.id !== saved?.id && o.kind === 'room' && room && same(o.place, place) && same(o.name, name))) errors.name = `${name.trim()} is already listed at this property`
  if (!/^\d+$/.test(capacity.trim()) || Number(capacity) < 1 || Number(capacity) > 60) errors.capacity = 'Enter a whole number from 1 to 60'
  else if (saved && Number(capacity) < saved.occupied) errors.capacity = `${saved.occupied} golfers are in this room`
  if (room && choice === 'Other' && !BED_WORD.test(otherBeds)) errors.beds = 'Say what kind of beds, such as 3 twins or a queen and a futon'

  const save = useAction((d: FormData) => {
    const body = {
      kind, place: place.trim(), name: name.trim(), capacity: Number(capacity), room_type: room ? text(d, 'room_type') : null,
      beds: room ? beds || null : null, departs_at: !room && text(d, 'departs_at') ? zonedToIso(optional(d, 'departs_at')!, myZone) : null,
    }
    return saved ? api.put(`/api/resources/${saved.id}`, body) : api.post(`${base}/resources`, body)
  }, id, onClose)
  const fromServer = Object.fromEntries(fieldProblems(save.error).map((p) => [p.field, p.message]))
  const show = (field: string) => (checked ? errors[field] : undefined) ?? fromServer[field]

  return (
    <Dialog title={saved ? `Edit room ${saved.name}` : room ? 'Add a room' : 'Add a ride'} onClose={onClose}>
      <Form onSubmit={(d) => { setChecked(true); if (!Object.keys(errors).length) save.mutate(d) }}>
        <Input label={room ? 'Property' : 'Route'} name="place" maxLength={200} value={place} onChange={(e) => { setPlace(e.target.value); save.reset() }} error={show('place')} placeholder={room ? 'Pine Lodge' : 'Airport to lodge'} />
        <Input label={room ? 'Room number' : 'Vehicle'} name="name" maxLength={room ? 20 : 120} value={name} onChange={(e) => { setName(e.target.value); save.reset() }} error={show('name')} placeholder={room ? '101 or A-101' : 'Van'} />
        <Input label={room ? 'Sleeps' : 'Seats'} name="capacity" inputMode="numeric" value={capacity} onChange={(e) => { setCapacity(e.target.value); save.reset() }} error={show('capacity')} />
        {room ? (
          <>
            <Select label="Room type" name="room_type" defaultValue={saved?.room_type ?? 'shared'} options={['shared', 'private', 'suite'].map((t) => [t, words(t)] as const)} />
            <Select label="Beds" value={choice} onChange={(e) => { setChoice(e.target.value); save.reset() }} options={[['', 'Not specified'], ...BEDS.map((b) => [b, b] as const), ['Other', 'Other']]} />
            {choice === 'Other' && <Input label="Describe the beds" name="beds" maxLength={120} value={otherBeds} onChange={(e) => { setOtherBeds(e.target.value); save.reset() }} error={show('beds')} />}
          </>
        ) : <Input label="Leaves at" name="departs_at" type="datetime-local" />}
        <Submit action={save}>{saved ? 'Save room' : `Add ${kind}`}</Submit>
      </Form>
    </Dialog>
  )
}
