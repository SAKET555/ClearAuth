import type { Fact } from '@/api'

/** The note, with the text behind every verified fact highlighted. */
export function NoteView({ note, facts }: { note: string; facts: Record<string, Fact> }) {
  // Python counts characters, JavaScript counts UTF-16 units. They differ for some symbols, so split by character.
  const characters = Array.from(note)
  const names: string[][] = characters.map(() => [])
  for (const [name, fact] of Object.entries(facts)) {
    if (fact.status !== 'verified' || !fact.note_span) continue
    for (let i = fact.note_span[0]; i < fact.note_span[1]; i++) names[i]?.push(name.replaceAll('_', ' '))
  }

  // Join neighbouring characters that support the same facts. Quotes may overlap.
  const parts: { text: string; label: string }[] = []
  characters.forEach((character, i) => {
    const label = names[i].join(', ')
    const last = parts.at(-1)
    if (last && last.label === label) last.text += character
    else parts.push({ text: character, label })
  })

  return (
    <p className="whitespace-pre-wrap leading-7">
      {parts.map((part, i) =>
        part.label ? (
          <mark key={i} title={`Evidence for: ${part.label}`} className="rounded bg-yellow-200 px-0.5">
            {part.text}
          </mark>
        ) : (
          <span key={i}>{part.text}</span>
        ),
      )}
    </p>
  )
}
