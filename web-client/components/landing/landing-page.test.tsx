import { describe, expect, it, vi } from "vitest"
// @ts-ignore -- no @types/react-dom installed
import { renderToStaticMarkup } from "react-dom/server"

vi.mock("next/navigation", () => ({ usePathname: () => "/" }))

import { GITHUB_URL, LandingPage, MCP_URL, SOURCES } from "./landing-page"

const render = () => {
  const div = document.createElement("div")
  div.innerHTML = renderToStaticMarkup(<LandingPage />)
  return div
}

describe("LandingPage", () => {
  it("has one h1, the hero headline", () => {
    const h1s = render().querySelectorAll("h1")
    expect(h1s).toHaveLength(1)
    expect(h1s[0].textContent).toContain("trace to the source")
  })

  it("sends the hero buttons to Chat and Search", () => {
    const page = render()
    const start = [...page.querySelectorAll("a")].find((a) => a.textContent?.includes("Start a chat"))
    const search = [...page.querySelectorAll("a")].find((a) => a.textContent === "Search the library")
    expect(start?.getAttribute("href")).toBe("/chat")
    expect(search?.getAttribute("href")).toBe("/search")
  })

  it("links each of the three sources to its site in a new tab", () => {
    const page = render()
    expect(SOURCES.map((s) => s.name)).toEqual(["BC Cancer", "Canadian Cancer Society", "Cleveland Clinic"])
    for (const source of SOURCES) {
      const link = page.querySelector(`a[href="${source.url}"]`)
      expect(link?.textContent).toBe(source.name)
      expect(link?.getAttribute("target")).toBe("_blank")
      expect(link?.getAttribute("rel")).toBe("noopener noreferrer")
    }
  })

  it("opens with the full medical disclaimer, shown once", () => {
    const page = render()
    const notice = page.querySelector("main")?.firstElementChild
    expect(notice?.getAttribute("aria-labelledby")).toBe("disclaimer-heading")
    expect(page.querySelectorAll("#disclaimer-heading")).toHaveLength(1)
    expect(page.textContent).not.toContain("Consult healthcare professionals for medical advice.")
    const text = notice?.textContent ?? ""
    expect(text).toContain("is not medical advice")
    expect(text).toContain("not for emergencies")
  })

  it("has an MCP feature card, marked New, with Claude setup steps", () => {
    const card = [...render().querySelectorAll("h3")].find((h) => h.textContent === "Ask from Claude (MCP)")
      ?.parentElement
    expect(card?.textContent).toContain("New")
    expect(card?.querySelectorAll("ol li")).toHaveLength(4)
    expect(card?.textContent).toContain(MCP_URL)
    const setup = card?.querySelector(`a[href="${GITHUB_URL}#use-care-beacon-from-claude-mcp"]`)
    expect(setup?.getAttribute("target")).toBe("_blank")
  })

  it("has no app icon above the hero headline", () => {
    expect(render().querySelector("h1")?.previousElementSibling).toBeNull()
  })

  it("links to the GitHub repository", () => {
    expect(render().querySelector(`a[href="${GITHUB_URL}"]`)?.textContent).toBe("Source on GitHub")
  })

  it("shows the deployed version next to the name in the footer", () => {
    vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "4.0.0.42")
    try {
      expect(render().querySelector("footer")?.textContent).toContain("Care Beacon (v4.0.0.42)")
    } finally {
      vi.unstubAllEnvs()
    }
  })
})
