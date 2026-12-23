"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { api } from "../lib/api";

// Send the visitor to the chat if logged in, otherwise to the login page.
export default function Home() {
  const router = useRouter();
  useEffect(() => {
    api("/me")
      .then(() => router.replace("/chat"))
      .catch(() => router.replace("/login"));
  }, [router]);
  return <p className="loading">Loading…</p>;
}
