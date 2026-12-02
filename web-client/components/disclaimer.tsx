"use client"

import { useId, useSyncExternalStore } from "react"
import { ChevronDown, TriangleAlert } from "lucide-react"
import { cn } from "@/lib/utils"
import {
  getDisclaimerCollapsed,
  getServerDisclaimerCollapsed,
  setDisclaimerCollapsed,
  subscribeDisclaimer,
} from "@/lib/disclaimer-state"

// Styles key off <html data-disclaimer="collapsed"> (set before first paint, see lib/disclaimer-state)
// rather than React state, so a collapsed card renders collapsed from the first frame.
const WHEN_COLLAPSED = "[html[data-disclaimer=collapsed]_&]"

/**
 * The full medical disclaimer, shown as a boxed notice at the top of the page. A tap or click
 * anywhere on the card collapses it to the icon and title, and another expands it. The choice is
 * shared by every page and remembered across visits. The title is a real button (aria-expanded) so
 * keyboard and screen-reader users can toggle it too.
 */
export function Disclaimer({ className }: { className?: string }) {
  const collapsed = useSyncExternalStore(subscribeDisclaimer, getDisclaimerCollapsed, getServerDisclaimerCollapsed)
  const bodyId = useId()

  return (
    <section
      aria-labelledby="disclaimer-heading"
      onClick={() => setDisclaimerCollapsed(!getDisclaimerCollapsed())}
      className={cn(
        "flex cursor-pointer select-none items-start gap-4 rounded-xl border bg-muted px-6 py-6 transition-[padding]",
        `${WHEN_COLLAPSED}:py-3`,
        className,
      )}
    >
      <TriangleAlert className="mt-0.5 h-[22px] w-[22px] flex-none" aria-hidden="true" />
      <div className="min-w-0 flex-1 space-y-1.5">
        <h2 id="disclaimer-heading" className="font-semibold">
          {/* Its click bubbles to the section, which does the toggling. */}
          <button
            type="button"
            aria-expanded={!collapsed}
            aria-controls={bodyId}
            className="flex w-full items-center justify-between gap-2 rounded text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span>For educational purposes only</span>
            <ChevronDown
              className={cn("h-4 w-4 flex-none rotate-180 transition-transform", `${WHEN_COLLAPSED}:rotate-0`)}
              aria-hidden="true"
            />
          </button>
        </h2>
        <p id={bodyId} className={cn("text-sm text-muted-foreground", `${WHEN_COLLAPSED}:hidden`)}>
          Care Beacon shares general information from published patient-education material. It is not medical
          advice, cannot diagnose or treat any condition, and is not for emergencies. Talk to your doctor or care team
          about your own situation. In an emergency, call 911 or your local emergency number.
        </p>
      </div>
    </section>
  )
}
