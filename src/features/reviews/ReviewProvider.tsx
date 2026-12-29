import { createContext, useContext, useReducer, type Dispatch, type ReactNode } from 'react'
import { initialReviews, reviewReducer, type ReviewAction, type Reviews, type Service } from './reviewState'

const Context = createContext<{ state: Reviews; dispatch: Dispatch<ReviewAction> } | null>(null)

export function ReviewProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(reviewReducer, undefined, initialReviews)
  return <Context.Provider value={{ state, dispatch }}>{children}</Context.Provider>
}

export function useReviews() {
  const context = useContext(Context)
  if (!context) throw new Error('Missing ReviewProvider')
  const { state, dispatch } = context
  function clear(service: Service | 'all') {
    dispatch({ type: 'clear', service, fresh: initialReviews() })
  }
  return { state, clear }
}

export function useReview<K extends Service>(service: K) {
  const context = useContext(Context)
  if (!context) throw new Error('Missing ReviewProvider')
  const { state, dispatch } = context
  const current = state[service]
  type Slice = Reviews[K]
  function update(patch: Partial<Slice> | ((prev: Slice) => Partial<Slice> | null)) {
    const updatedAt = Date.now()
    dispatch({ type: 'update', service, id: current.id, apply: all => {
      const prev = all[service]
      const changes = typeof patch === 'function' ? patch(prev) : patch
      if (!changes) return all
      return { ...all, [service]: { ...prev, ...changes, updatedAt } }
    } })
  }
  return { current, update }
}
