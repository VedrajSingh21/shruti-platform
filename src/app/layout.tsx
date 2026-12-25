import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Source_Serif_4 } from "next/font/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
  display: "swap",
});

const sourceSerif = Source_Serif_4({
  variable: "--font-serif",
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "shruti. — Voice AI Engineering & Speech Research Platform",
  description:
    "Listen deeper. Build better. Developer-first Voice AI engineering platform for acoustic analysis, datasets, voice profiles, benchmarks, and controlled speech experiments.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${inter.variable} ${jetbrainsMono.variable} ${sourceSerif.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-[#F5F0E7] text-[#292923] selection:bg-[#E4B343]/35 selection:text-[#292923]">
        {children}
      </body>
    </html>
  );
}
