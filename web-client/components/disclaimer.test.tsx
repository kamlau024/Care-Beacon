import { afterEach, beforeEach, describe, expect, it } from "vitest"
import { act } from "react"
// @ts-ignore -- no @types/react-dom installed
import { createRoot } from "react-dom/client"

import { Disclaimer } from "./disclaimer"
import { DISCLAIMER_INIT_SCRIPT, DISCLAIMER_STORAGE_KEY } from "@/lib/disclaimer-state"

// Lets React's act() run outside a test framework integration.
;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

type Root = { render: (node: unknown) => void; unmount: () => void }
let container: HTMLDivElement
let roots: Root[] = []

const mount = () => {
  const el = document.createElement("div")
  container.appendChild(el)
  const root: Root = createRoot(el)
  roots.push(root)
  act(() => root.render(<Disclaimer />))
  return el
}

beforeEach(() => {
  localStorage.clear()
  delete document.documentElement.dataset.disclaimer
  container = document.createElement("div")
  document.body.appendChild(container)
})

afterEach(() => {
  act(() => roots.forEach((r) => r.unmount()))
  roots = []
  container.remove()
})

const expanded = (el: Element) => el.querySelector("button")!.getAttribute("aria-expanded")
const click = (el: Element) => act(() => el.dispatchEvent(new MouseEvent("click", { bubbles: true })))
const collapsedAttr = () => document.documentElement.dataset.disclaimer

describe("Disclaimer", () => {
  it("starts expanded on a first visit, with the notice controlled by the title button", () => {
    const el = mount()
    expect(expanded(el)).toBe("true")
    expect(collapsedAttr()).toBeUndefined()
    expect(el.querySelector("button")!.getAttribute("aria-controls")).toBe(el.querySelector("p")!.id)
  })

  it("collapses when the card is clicked anywhere, keeping the title, and expands again", () => {
    const el = mount()
    click(el.querySelector("p")!)
    expect(expanded(el)).toBe("false")
    expect(collapsedAttr()).toBe("collapsed")
    expect(el.querySelector("#disclaimer-heading")?.textContent).toBe("For educational purposes only")
    // The body is hidden by CSS keyed off <html data-disclaimer="collapsed">.
    expect(el.querySelector("p")!.className).toContain("[html[data-disclaimer=collapsed]_&]:hidden")

    click(el.querySelector("section")!)
    expect(expanded(el)).toBe("true")
    expect(collapsedAttr()).toBeUndefined()
  })

  it("toggles once per click on the title button", () => {
    const el = mount()
    click(el.querySelector("button")!)
    expect(expanded(el)).toBe("false")
    click(el.querySelector("button")!)
    expect(expanded(el)).toBe("true")
  })

  it("keeps every card on the page in the same state", () => {
    const a = mount()
    const b = mount()
    click(a.querySelector("p")!)
    expect(expanded(b)).toBe("false")
    click(b.querySelector("p")!)
    expect(expanded(a)).toBe("true")
  })

  it("remembers the collapsed state for the next visit", () => {
    click(mount().querySelector("p")!)
    expect(localStorage.getItem(DISCLAIMER_STORAGE_KEY)).toBe("collapsed")

    // Next visit: the head script restores the attribute before React renders.
    act(() => roots.forEach((r) => r.unmount()))
    roots = []
    delete document.documentElement.dataset.disclaimer
    new Function(DISCLAIMER_INIT_SCRIPT)()
    expect(collapsedAttr()).toBe("collapsed")
    expect(expanded(mount())).toBe("false")
  })

  it("forgets it once expanded again", () => {
    const el = mount()
    click(el.querySelector("p")!)
    click(el.querySelector("p")!)
    expect(localStorage.getItem(DISCLAIMER_STORAGE_KEY)).toBeNull()
    delete document.documentElement.dataset.disclaimer
    new Function(DISCLAIMER_INIT_SCRIPT)()
    expect(collapsedAttr()).toBeUndefined()
  })

  it("fires a window resize after each toggle, so the chat refits below it", () => {
    const el = mount()
    let resizes = 0
    const count = () => resizes++
    window.addEventListener("resize", count)
    click(el.querySelector("p")!)
    click(el.querySelector("p")!)
    window.removeEventListener("resize", count)
    expect(resizes).toBe(2)
  })
})
