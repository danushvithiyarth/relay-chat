import "./globals.css";

export const metadata = {
  title: "Team chat",
  description: "One chat room for the whole team.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
