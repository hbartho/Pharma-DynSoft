import * as React from "react"

import { cn } from "@/lib/utils"

// Tableau normal sur ordinateur, fiches empilées sur téléphone (styles .table-cards dans index.css).
// Le titre de chaque colonne est recopié dans data-label pour être affiché devant la valeur.
const ResponsiveTable = ({ className, ...props }) => {
  const ref = React.useRef(null)

  React.useLayoutEffect(() => {
    const table = ref.current
    const headRow = table?.tHead?.rows[0]
    if (!headRow) return
    const labels = Array.from(headRow.cells, (th) => th.textContent.trim())
    Array.from(table.tBodies).flatMap((body) => Array.from(body.rows)).forEach((row) => {
      if (row.cells.length !== labels.length) return
      Array.from(row.cells).forEach((cell, i) => {
        if (labels[i]) cell.setAttribute("data-label", labels[i])
        else cell.removeAttribute("data-label")
      })
    })
  })

  return <table ref={ref} className={cn("table-cards", className)} {...props} />
}

export { ResponsiveTable }
