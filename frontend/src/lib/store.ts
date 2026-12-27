/**
 * Durable device storage for scoring without signal. A score is written here, with strict
 * durability, before the screen says it is saved. It is only removed once the server has
 * answered for that exact entry.
 */
export interface QueuedScore {
  id: string
  user_id: string
  round_id: string
  player_id: string
  hole: number
  result: 'strokes' | 'picked_up' | 'cleared'
  strokes: number | null
  parents: string[]
  device_seq: number
  recorded_at: string
  /** Set when the server refused this entry. It is kept and shown, never dropped silently. */
  refused?: string
}

export interface SavedUser { id: string; first_name: string; last_name: string }

let opening: Promise<IDBDatabase> | null = null

function open(): Promise<IDBDatabase> {
  opening ??= new Promise((resolve, reject) => {
    const request = indexedDB.open('golftrip', 1)
    request.onupgradeneeded = () => {
      request.result.createObjectStore('queue', { keyPath: 'id' })
      request.result.createObjectStore('rounds')
      request.result.createObjectStore('meta')
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => { opening = null; reject(request.error) }
  })
  return opening
}

async function tx<T>(store: string, mode: IDBTransactionMode, run: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open()
  return new Promise((resolve, reject) => {
    const transaction = db.transaction(store, mode, mode === 'readwrite' ? { durability: 'strict' } : undefined)
    const request = run(transaction.objectStore(store))
    transaction.oncomplete = () => resolve(request.result)
    transaction.onerror = transaction.onabort = () => reject(transaction.error)
  })
}

export const store = {
  add: (score: QueuedScore) => tx('queue', 'readwrite', (s) => s.put(score)),
  remove: (id: string) => tx('queue', 'readwrite', (s) => s.delete(id)),
  /** Reads what is already waiting and writes the new entry in one durable transaction: one storage trip, not two. */
  addAfter: async (build: (waiting: QueuedScore[]) => QueuedScore): Promise<QueuedScore> => {
    const db = await open()
    return new Promise((resolve, reject) => {
      const transaction = db.transaction('queue', 'readwrite', { durability: 'strict' })
      const queue = transaction.objectStore('queue')
      const all = queue.getAll()
      let entry: QueuedScore
      all.onsuccess = () => { entry = build(all.result as QueuedScore[]); queue.put(entry) }
      transaction.oncomplete = () => resolve(entry)
      transaction.onerror = transaction.onabort = () => reject(transaction.error)
    })
  },
  queue: async (userId: string, roundId?: string) =>
    ((await tx('queue', 'readonly', (s) => s.getAll())) as QueuedScore[])
      .filter((q) => q.user_id === userId && (!roundId || q.round_id === roundId))
      .sort((a, b) => a.device_seq - b.device_seq),
  saveRound: (userId: string, id: string, value: unknown) => tx('rounds', 'readwrite', (s) => s.put(value, `${userId}:${id}`)),
  round: <T,>(userId: string, id: string) => tx('rounds', 'readonly', (s) => s.get(`${userId}:${id}`)) as Promise<T | undefined>,
  /** Rounds opened on this device by this person, for when there is no connection. */
  rounds: async <T,>(userId: string) => {
    const [keys, values] = await Promise.all([tx('rounds', 'readonly', (s) => s.getAllKeys()), tx('rounds', 'readonly', (s) => s.getAll())])
    return (values as T[]).filter((_, i) => String(keys[i]).startsWith(`${userId}:`))
  },
  forgetRounds: () => tx('rounds', 'readwrite', (s) => s.clear()),
  user: () => tx('meta', 'readonly', (s) => s.get('user')) as Promise<SavedUser | undefined>,
  setUser: (user: SavedUser | null) => tx('meta', 'readwrite', (s) => (user ? s.put(user, 'user') : s.delete('user')) as IDBRequest),
  async device(): Promise<string> {
    const known = (await tx('meta', 'readonly', (s) => s.get('device'))) as string | undefined
    if (known) return known
    const id = crypto.randomUUID()
    await tx('meta', 'readwrite', (s) => s.put(id, 'device'))
    return id
  },
}
