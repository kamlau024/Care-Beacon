"use client"

import { useEffect, useId, useRef, useState } from "react"
import { ChevronDown, TriangleAlert } from "lucide-react"
import { cn } from "@/lib/utils"

/**
 * The full medical disclaimer, shown as a boxed notice at the top of the page. It starts expanded;
 * a tap or click anywhere on the card collapses it to the icon and title, and another expands it.
 * The title is a real button (aria-expanded) so keyboard and screen-reader users can toggle it too.
 */
export function Disclaimer({ className }: { className?: string }) {
  const [expanded, setExpanded] = useState(true)
  const bodyId = useId()
  const firstRender = useRef(true)

  // Content below (the chat, which fits itself to the window) refits on resize; the card changing
  // height moves it without the window resizing, so announce one.
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false
      return
    }
    window.dispatchEvent(new Event("resize"))
  }, [expanded])

  return (
    <section
      aria-labelledby="disclaimer-heading"
      onClick={() => setExpanded((e) => !e)}
      className={cn(
        "flex cursor-pointer select-none items-start gap-4 rounded-xl border bg-muted px-6 transition-[padding]",
        expanded ? "py-6" : "py-3",
        className,
      )}
    >
      <TriangleAlert className="mt-0.5 h-[22px] w-[22px] flex-none" aria-hidden="true" />
      <div className="min-w-0 flex-1 space-y-1.5">
        <h2 id="disclaimer-heading" className="font-semibold">
          {/* Its click bubbles to the section, which does the toggling. */}
          <button
            type="button"
            aria-expanded={expanded}
            aria-controls={bodyId}
            className="flex w-full items-center justify-between gap-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded"
          >
            <span>For educational purposes only</span>
            <ChevronDown
              className={cn("h-4 w-4 flex-none transition-transform", expanded && "rotate-180")}
              aria-hidden="true"
            />
          </button>
        </h2>
        <p id={bodyId} hidden={!expanded} className="text-sm text-muted-foreground">
          Care Beacon shares general information from published patient-education material. It is not medical
          advice, cannot diagnose or treat any condition, and is not for emergencies. Talk to your doctor or care team
          about your own situation. In an emergency, call 911 or your local emergency number.
        </p>
      </div>
    </section>
  )
}
