"use client";

import { createContext, useCallback, useEffect, useState, type ReactNode } from "react";

export type Profile = { id: string; email: string; name: string; picture_url: string | null };
export const AuthContext = createContext<{ profile: Profile | null; signOut: () => Promise<void> }>({ profile: null, signOut: async () => {} });
type Status = "loading" | "signed-out" | "signed-in" | "error";

export default function AuthGate({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [error, setError] = useState("");

  const loadProfile = useCallback(async () => {
    try {
      const response = await fetch("/api/backend/auth/me", { cache: "no-store" });
      if (response.status === 401) {
        setProfile(null);
        setStatus("signed-out");
        return;
      }
      if (!response.ok) throw new Error("Could not verify your session. Please try again.");
      setProfile((await response.json()) as Profile);
      setStatus("signed-in");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication service unavailable.");
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function checkSession() {
      try {
        const response = await fetch("/api/backend/auth/me", { cache: "no-store" });
        if (cancelled) return;
        if (response.status === 401) {
          setStatus("signed-out");
          return;
        }
        if (!response.ok) throw new Error("Could not verify your session. Please try again.");
        setProfile((await response.json()) as Profile);
        setStatus("signed-in");
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Authentication service unavailable.");
        setStatus("error");
      }
    }
    void checkSession();
    return () => { cancelled = true; };
  }, []);

  async function signOut() {
    try {
      await fetch("/api/backend/auth/logout", { method: "POST", cache: "no-store" });
    } finally {
      setProfile(null);
      setStatus("signed-out");
    }
  }

  if (status === "loading") {
    return <main className="loading-screen"><div className="brand-mark">K</div><span>Checking your session…</span></main>;
  }

  if (status === "error") {
    return <main className="auth-screen"><section className="auth-card"><div className="brand-mark">K</div><h1>Authentication unavailable</h1><p>{error}</p><button className="button button-primary auth-google-button" onClick={() => { setStatus("loading"); void loadProfile(); }}>Try again</button></section></main>;
  }

  if (status === "signed-out") {
    return <main className="auth-screen"><section className="auth-card">
      <div className="brand-mark">K</div><p className="eyebrow">PRIVATE KNOWLEDGE WORKSPACE</p>
      <h1>Welcome to KnowledgeForge</h1>
      <p>Sign in with your Google account to access your private workspaces and documents.</p>
      <button type="button" className="button button-primary auth-google-button" onClick={() => window.location.assign(new URL("/api/backend/auth/google/start", window.location.origin).toString())}>Continue with Google</button>
      <span className="auth-footnote">Google sign-in · No Gmail access requested</span>
    </section></main>;
  }

  return <AuthContext.Provider value={{ profile, signOut }}>
    <div className="authenticated-shell">{children}</div>
  </AuthContext.Provider>;
}
