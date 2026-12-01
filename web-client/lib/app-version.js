// Works out the version shown in the landing-page footer: "<base>.<PR#>", e.g. 4.0.0.42.
//
// CommonJS on purpose: next.config.js requires it at build time, and the Vitest
// suite imports the same functions.

const MERGE_SUBJECT = /^Merge pull request #(\d+)\b/

/** The PR number in a GitHub merge-commit subject, or null if it isn't one. */
function prNumberFromSubject(subject) {
  const match = MERGE_SUBJECT.exec((subject || "").trim())
  return match ? match[1] : null
}

/**
 * The full version string.
 *
 * The PR number comes from, in order:
 * 1. `CARE_BEACON_PR`, which `make deploy` passes as a build env var;
 * 2. `VERCEL_GIT_COMMIT_MESSAGE`, when Vercel built from a git push;
 * 3. the latest merge commit in the local checkout (`gitSubject`).
 * With none of these, the base version is returned on its own.
 */
function resolveAppVersion({ base, env = {}, gitSubject = "" }) {
  const explicit = (env.CARE_BEACON_PR || "").trim()
  const pr =
    (/^\d+$/.test(explicit) ? explicit : null) ||
    prNumberFromSubject(env.VERCEL_GIT_COMMIT_MESSAGE) ||
    prNumberFromSubject(gitSubject)
  return pr ? `${base}.${pr}` : base
}

module.exports = { prNumberFromSubject, resolveAppVersion }
