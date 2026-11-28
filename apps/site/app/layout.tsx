import type { Metadata, Viewport } from "next";
import { SITE_URL } from "@/lib/config";
import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";
import "./globals.css";

const title = "Ondra: AI agents that staff your dealership";
const description =
  "Ondra answers every call, WhatsApp, text and email your dealership gets, qualifies the buyer, books the visit and hands the right conversations to the right person. VIPs always reach you directly.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title,
  description,
  // The link preview (iMessage, WhatsApp, Slack, LinkedIn). Without one, apps picked the largest picture on the page,
  // the floor tour's robot desks. Source: design/brand/og (re-render with the HTML there).
  openGraph: { title, description, type: "website", siteName: "Ondra",
               images: [{ url: "/og.jpg", width: 1200, height: 630, alt: "Ondra: your dealership, fully staffed." }] },
  twitter: { card: "summary_large_image", title, description, images: ["/og.jpg"] },
  icons: { icon: "/favicon.svg" },
};

export const viewport: Viewport = {
  themeColor: "#0B0907",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
      </head>
      <body className="font-sans">{children}</body>
    </html>
  );
}
