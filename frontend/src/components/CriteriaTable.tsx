import type { Criterion } from '@/api'
import { OutcomeBadge } from '@/components/StatusBadge'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

interface Props {
  criteria: Criterion[]
  onOpenSection: (section: string) => void
}

export function CriteriaTable({ criteria, onOpenSection }: Props) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Result</TableHead>
          <TableHead>Requirement</TableHead>
          <TableHead>Policy</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {criteria.map((row) => (
          <TableRow key={row.criterion_id}>
            <TableCell className="align-top">
              <OutcomeBadge outcome={row.outcome} />
            </TableCell>
            <TableCell className="whitespace-normal">
              <div className="font-medium">{row.description}</div>
              <div className="text-muted-foreground">{row.reason}</div>
              {row.quote && <div className="text-muted-foreground italic">“{row.quote}”</div>}
            </TableCell>
            <TableCell className="align-top">
              <Button variant="link" className="h-auto p-0 underline" onClick={() => onOpenSection(row.section)}>
                §{row.section}
              </Button>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
