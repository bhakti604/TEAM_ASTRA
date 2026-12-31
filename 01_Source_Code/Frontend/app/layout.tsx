import type { Metadata, Viewport } from "next";
import { Noto_Sans, Noto_Sans_Devanagari } from "next/font/google";
import { AppInstall } from "@/components/common/AppInstall";
import "./globals.css";

// Variable fonts: every weight from regular to extra bold in one file per script.
const noto = Noto_Sans({ variable: "--font-noto", subsets: ["latin"], display: "swap" });
const notoDeva = Noto_Sans_Devanagari({ variable: "--font-noto-deva", subsets: ["devanagari"], display: "swap" });

export const metadata: Metadata = {
  title: "PRATISAAD · प्रतिसाद",
  description: "Grievance redressal for Nanded district: file and track complaints in Marathi, Hindi or English.",
  applicationName: "PRATISAAD",
  appleWebApp: { capable: true, title: "प्रतिसाद", statusBarStyle: "default" },
  icons: { icon: "/icons/icon-192.png", apple: "/icons/apple-touch-icon.png" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  interactiveWidget: "resizes-content", // the keyboard shrinks the page instead of covering the text box
  themeColor: "#9caf88",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // suppressHydrationWarning: the Android shell adds its safe-area sizes to this one element before React starts
    <html suppressHydrationWarning data-scroll-behavior="smooth" lang="mr" className={`${noto.variable} ${notoDeva.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <AppInstall />
        {children}
      </body>
    </html>
  );
}
