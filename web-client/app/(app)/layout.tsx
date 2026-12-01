import { Disclaimer } from "@/components/disclaimer"
import { SiteHeader } from "@/components/site-header"
import { SearchStateProvider } from "@/components/search-state"

// Shared by /chat, /search and /stats. Keep main's bottom padding (pb-8) in step with CHAT_BOTTOM_GAP in
// components/chat/chat.tsx, which fits the chat to the window below the disclaimer.
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-background">
      <SiteHeader />
      <main className="container max-w-6xl mx-auto px-4 md:px-8 pt-4 pb-8">
        {/* Part of the page, not the sticky header: it scrolls away with the content. */}
        <Disclaimer className="mb-6" />
        <SearchStateProvider>
          <div className="space-y-8">{children}</div>
        </SearchStateProvider>
      </main>
    </div>
  )
}
