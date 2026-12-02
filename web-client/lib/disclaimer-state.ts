/**
 * Whether the disclaimer card is collapsed, shared by every page's card and kept across visits.
 *
 * The landing page and the app pages each render their own <Disclaimer>, so the state lives here,
 * not in the component. It is saved in localStorage and mirrored onto <html data-disclaimer>, which
 * DISCLAIMER_INIT_SCRIPT sets before first paint so a collapsed card never flashes open. Storage can
 * be unavailable (private windows, blocked site data); the card then just starts expanded.
 */

export const DISCLAIMER_STORAGE_KEY = "care-beacon:disclaimer"
const COLLAPSED = "collapsed"

/** Runs in <head> before the page paints; the card's CSS keys off the attribute it sets. */
export const DISCLAIMER_INIT_SCRIPT = `try{if(localStorage.getItem(${JSON.stringify(
  DISCLAIMER_STORAGE_KEY,
)})===${JSON.stringify(COLLAPSED)})document.documentElement.dataset.disclaimer=${JSON.stringify(COLLAPSED)}}catch(e){}`

const listeners = new Set<() => void>()

function read(): boolean {
  try {
    return window.localStorage.getItem(DISCLAIMER_STORAGE_KEY) === COLLAPSED
  } catch {
    return false
  }
}

function mirror(collapsed: boolean) {
  if (collapsed) document.documentElement.dataset.disclaimer = COLLAPSED
  else delete document.documentElement.dataset.disclaimer
}

export function subscribeDisclaimer(listener: () => void) {
  listeners.add(listener)
  // Another tab changed it.
  const onStorage = (e: StorageEvent) => {
    if (e.key !== DISCLAIMER_STORAGE_KEY) return
    mirror(read())
    listener()
  }
  window.addEventListener("storage", onStorage)
  return () => {
    listeners.delete(listener)
    window.removeEventListener("storage", onStorage)
  }
}

/** The attribute is the client's source of truth: it still holds if storage refused the write. */
export const getDisclaimerCollapsed = () => document.documentElement.dataset.disclaimer === COLLAPSED

/** The server always renders the card expanded; the client corrects it during hydration. */
export const getServerDisclaimerCollapsed = () => false

export function setDisclaimerCollapsed(collapsed: boolean) {
  try {
    if (collapsed) window.localStorage.setItem(DISCLAIMER_STORAGE_KEY, COLLAPSED)
    else window.localStorage.removeItem(DISCLAIMER_STORAGE_KEY)
  } catch {
    // Not saved; it still applies to this page view through the attribute below.
  }
  mirror(collapsed)
  listeners.forEach((l) => l())
  // The chat fits itself to the window on resize; the card changing height moves it without one.
  window.dispatchEvent(new Event("resize"))
}
