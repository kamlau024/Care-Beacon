import { TriangleAlert } from "lucide-react"
import { cn } from "@/lib/utils"

/** The full medical disclaimer, shown as a boxed notice at the top of the page. */
export function Disclaimer({ className }: { className?: string }) {
  return (
    <section
      aria-labelledby="disclaimer-heading"
      className={cn("flex items-start gap-4 rounded-xl border bg-muted p-6", className)}
    >
      <TriangleAlert className="mt-0.5 h-[22px] w-[22px] flex-none" aria-hidden="true" />
      <div className="space-y-1.5">
        <h2 id="disclaimer-heading" className="font-semibold">
          For educational purposes only
        </h2>
        <p className="text-sm text-muted-foreground">
          Care Beacon shares general information from published patient-education material. It is not medical
          advice, cannot diagnose or treat any condition, and is not for emergencies. Talk to your doctor or care team
          about your own situation. In an emergency, call 911 or your local emergency number.
        </p>
      </div>
    </section>
  )
}
