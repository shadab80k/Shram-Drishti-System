import type { Metadata } from "next";
import "./globals.css";
import { Navbar } from "@/components/Navbar";

export const metadata: Metadata = {
  title: "Shram-Drishti AI | Inspection Priority Dashboard",
  description:
    "Explainable, evidence-grounded decision-support for labour-code compliance inspection prioritization. AI decision-support, not decision-maker.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased">
        <Navbar />
        <main className="mx-auto max-w-[1400px] px-4 pb-16 pt-6 sm:px-6">
          {children}
        </main>
        <footer className="border-t border-[#1e2a44] px-6 py-4 text-center text-xs text-[#8fa3c0]">
          Shram-Drishti AI — reference implementation with synthetic demo data.
          Risk scores guide inspection priority only; they are not legal
          conclusions. Final decisions rest with the inspector.
        </footer>
      </body>
    </html>
  );
}
