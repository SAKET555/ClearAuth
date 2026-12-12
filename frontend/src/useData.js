import { useCallback, useEffect, useState } from 'react'

/** Load something when a page opens, and offer `reload` to fetch it again. `load` must be a stable function. */
export function useData(load) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const reload = useCallback(() => {
    load().then(
      (result) => {
        setData(result)
        setError(null)
      },
      (problem) => setError(problem),
    )
  }, [load])
  useEffect(reload, [reload])
  return { data, error, reload }
}
