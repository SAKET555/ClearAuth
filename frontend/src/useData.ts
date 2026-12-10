import { useCallback, useEffect, useState } from 'react'

/** Load something when a page opens, and offer `reload` to fetch it again. `load` must be a stable function. */
export function useData<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const reload = useCallback(() => {
    load().then(
      (result) => {
        setData(result)
        setError(null)
      },
      (problem: Error) => setError(problem),
    )
  }, [load])
  useEffect(reload, [reload])
  return { data, error, reload }
}
