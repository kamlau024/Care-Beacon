import { afterEach, beforeEach, describe, expect, it } from "vitest"
import { act } from "react"
// @ts-ignore -- no @types/react-dom installed
import { createRoot } from "react-dom/client"

import { Disclaimer } from "./disclaimer"

// Lets React's act() run outside a test framework integration.
;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let container: HTMLDivElement
let root: { render: (node: unknown) => void; unmount: () => void }

beforeEach(() => {
  container = document.createElement("div")
  document.body.appendChild(container)
  root = createRoot(container)
  act(() => root.render(<Disclaimer />))
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

const button = () => container.querySelector("button")!
const body = () => container.querySelector("p")!
const click = (el: Element) => act(() => el.dispatchEvent(new MouseEvent("click", { bubbles: true })))

describe("Disclaimer", () => {
  it("starts expanded, with the full notice showing", () => {
    expect(button().getAttribute("aria-expanded")).toBe("true")
    expect(body().hidden).toBe(false)
    expect(button().getAttribute("aria-controls")).toBe(body().id)
  })

  it("collapses to the icon and title when the card is clicked anywhere, and expands again", () => {
    click(body())
    expect(button().getAttribute("aria-expanded")).toBe("false")
    expect(body().hidden).toBe(true)
    expect(container.querySelector("#disclaimer-heading")?.textContent).toBe("For educational purposes only")
    expect(container.querySelector("svg")).not.toBeNull()

    click(container.querySelector("section")!)
    expect(button().getAttribute("aria-expanded")).toBe("true")
    expect(body().hidden).toBe(false)
  })

  it("fires a window resize after each toggle, so the chat refits below it", () => {
    let resizes = 0
    const count = () => resizes++
    window.addEventListener("resize", count)
    click(body())
    click(body())
    window.removeEventListener("resize", count)
    expect(resizes).toBe(2)
  })

  it("toggles once per click on the title button", () => {
    click(button())
    expect(button().getAttribute("aria-expanded")).toBe("false")
    click(button())
    expect(button().getAttribute("aria-expanded")).toBe("true")
  })
})
