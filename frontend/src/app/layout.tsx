import type { Metadata } from "next";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";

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
        <Sidebar />
        {/* content sits beside the fixed 260px sidebar on desktop */}
        <div className="lg:pl-[260px]">
          <main className="mx-auto max-w-[1280px] px-4 pb-16 pt-6 sm:px-8">{children}</main>
          <footer className="border-t border-[#e7e9ee] bg-white px-6 py-5">
            <p className="mx-auto max-w-[1280px] text-center text-xs leading-relaxed text-[#667085]">
              <span className="font-semibold text-[#344054]">Shram-Drishti AI</span> — reference
              implementation with synthetic demo data. Risk scores guide inspection priority only;
              they are not legal conclusions. Final decisions rest with the inspector.
            </p>
          </footer>
        </div>
      </body>
    </html>
  );
}
