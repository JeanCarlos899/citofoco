import type { Metadata } from "next"
import { Station } from "@/components/station"
import "@fontsource-variable/inter"
import "./globals.css"
import "./station.css"

export const metadata: Metadata = {
  title: "CitoFoco · Estação de revisão",
  description: "Biblioteca de lâminas e revisão assistida de campos citológicos.",
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pt-BR">
      <body className="antialiased">
        {children}
        <Station />
      </body>
    </html>
  )
}
