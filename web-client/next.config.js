const { execFileSync } = require("node:child_process")
const { version: baseVersion } = require("./package.json")
const { resolveAppVersion } = require("./lib/app-version")

/** Subject of the latest merge on this branch, or "" when git isn't available (e.g. a Vercel build of a CLI upload). */
function latestMergeSubject() {
  try {
    return execFileSync("git", ["log", "--first-parent", "--merges", "-1", "--format=%s"], {
      stdio: ["ignore", "pipe", "ignore"],
    })
      .toString()
      .trim()
  } catch {
    return ""
  }
}

const appVersion = resolveAppVersion({ base: baseVersion, env: process.env, gitSubject: latestMergeSubject() })

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Inlined at build time; shown in the landing-page footer as "Care Beacon (v4.0.0.42)".
  env: { NEXT_PUBLIC_APP_VERSION: appVersion },
  async redirects() {
    // The nav label is "Statistics" but the page lives at /stats; catch people typing the label.
    return [{ source: "/statistics", destination: "/stats", permanent: true }]
  },
}

module.exports = nextConfig
