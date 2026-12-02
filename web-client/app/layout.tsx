import type { Metadata } from "next"
import { Inter } from "next/font/google"
import "./globals.css"
import { ThemeProvider } from "@/components/theme-provider"
import { DISCLAIMER_INIT_SCRIPT } from "@/lib/disclaimer-state"

const inter = Inter({ subsets: ["latin"] })

export const metadata: Metadata = {
  title: "Care Beacon",
  description: "Cited cancer information from BC Cancer, the Canadian Cancer Society and Cleveland Clinic",
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Applies a remembered collapsed disclaimer before first paint, so it doesn't flash open. */}
        <script dangerouslySetInnerHTML={{ __html: DISCLAIMER_INIT_SCRIPT }} />
      </head>
      <body className={inter.className}>
        <ThemeProvider
          attribute="class"
          defaultTheme="system"
          enableSystem
          disableTransitionOnChange
        >
          {children}
        </ThemeProvider>
      </body>
    </html>
  )
}
