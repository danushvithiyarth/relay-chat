"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "../lib/api";

// One form for both login and registration.
export default function AuthForm({ mode }) {
  const router = useRouter();
  const isRegister = mode === "register";
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = JSON.stringify({ username: username.trim().toLowerCase(), password });
      if (isRegister) await api("/register", { method: "POST", body });
      await api("/login", { method: "POST", body });
      router.push("/chat");
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <h1>{isRegister ? "Create your account" : "Sign in to Team chat"}</h1>
      <p className="muted">
        {isRegister ? "Pick a username. Others will see it next to your messages." : "Everyone on the team talks in one room."}
      </p>
      <form onSubmit={submit}>
        <label htmlFor="username">Username</label>
        <input id="username" value={username} onChange={(e) => setUsername(e.target.value)}
               autoComplete="username" autoCapitalize="none" required minLength={3} maxLength={30} />
        <label htmlFor="password">Password</label>
        <input id="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
               autoComplete={isRegister ? "new-password" : "current-password"} required minLength={isRegister ? 8 : 1} maxLength={128} />
        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" disabled={busy}>
          {busy ? "Please wait…" : isRegister ? "Create account" : "Sign in"}
        </button>
      </form>
      <p className="muted">
        {isRegister ? <>Already have an account? <Link href="/login">Sign in</Link></>
                    : <>New here? <Link href="/register">Create an account</Link></>}
      </p>
    </main>
  );
}
