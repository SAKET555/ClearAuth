import { Component, type ReactNode } from 'react'
import { ApiError, saveToken } from '@/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

/** Shows any page's error. If the server asks for an access token, it shows a form for it instead. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  render() {
    const { error } = this.state
    if (!error) return this.props.children
    if (!(error instanceof ApiError) || error.status !== 401) {
      return (
        <p role="alert" className="text-rose-700">
          Something went wrong: {error.message}
        </p>
      )
    }
    return (
      <form
        className="max-w-sm space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          saveToken(String(new FormData(event.currentTarget).get('token')))
          this.setState({ error: null })
        }}
      >
        <label className="block space-y-2">
          <span>Access token</span>
          <Input name="token" type="password" autoFocus />
        </label>
        <Button type="submit">Continue</Button>
      </form>
    )
  }
}
