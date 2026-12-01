import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { describe, expect, it } from "vitest"
import pkg from "../package.json"
import { prNumberFromSubject, resolveAppVersion } from "./app-version"

describe("prNumberFromSubject", () => {
  it("reads the PR number from a GitHub merge subject", () => {
    expect(prNumberFromSubject("Merge pull request #42 from kamlau024/fix/chat-partial-answers")).toBe("42")
  })

  it("ignores subjects that are not PR merges", () => {
    expect(prNumberFromSubject("docs: mention pull request #42")).toBeNull()
    expect(prNumberFromSubject("Merge branch 'main'")).toBeNull()
    expect(prNumberFromSubject("")).toBeNull()
    expect(prNumberFromSubject(undefined)).toBeNull()
  })
})

describe("resolveAppVersion", () => {
  const base = "4.0.0"

  it("appends the PR number passed by make deploy", () => {
    expect(resolveAppVersion({ base, env: { CARE_BEACON_PR: "42" } })).toBe("4.0.0.42")
  })

  it("prefers the explicit PR number over git metadata", () => {
    const env = { CARE_BEACON_PR: "43", VERCEL_GIT_COMMIT_MESSAGE: "Merge pull request #42 from x/y" }
    expect(resolveAppVersion({ base, env, gitSubject: "Merge pull request #41 from x/z" })).toBe("4.0.0.43")
  })

  it("falls back to Vercel's commit message, then the local merge commit", () => {
    expect(resolveAppVersion({ base, env: { VERCEL_GIT_COMMIT_MESSAGE: "Merge pull request #42 from x/y" } })).toBe(
      "4.0.0.42",
    )
    expect(resolveAppVersion({ base, gitSubject: "Merge pull request #41 from x/z" })).toBe("4.0.0.41")
  })

  it("ignores a non-numeric explicit value", () => {
    expect(resolveAppVersion({ base, env: { CARE_BEACON_PR: "abc" }, gitSubject: "Merge pull request #41 from x" })).toBe(
      "4.0.0.41",
    )
  })

  it("returns the base version when no PR number is known", () => {
    expect(resolveAppVersion({ base })).toBe("4.0.0")
  })
})

it("web base version matches the API's API_VERSION", () => {
  const mainPy = readFileSync(resolve(process.cwd(), "../api/src/api/main.py"), "utf8")
  const apiVersion = /^API_VERSION = "([^"]+)"/m.exec(mainPy)?.[1]
  expect(pkg.version).toBe(apiVersion)
})
