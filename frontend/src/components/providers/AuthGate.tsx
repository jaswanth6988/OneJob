"use client";
import { useEffect, useState, FormEvent } from "react";
import { BriefcaseBusiness, CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
export default function AuthGate({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false),
    [signed, setSigned] = useState(false),
    [register, setRegister] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    setSigned(!!localStorage.getItem("token"));
    setReady(true);
    const logout = () => {
      setRegister(false);
      setError("");
      setSigned(false);
    };
    window.addEventListener("auth-expired", logout);
    return () => window.removeEventListener("auth-expired", logout);
  }, []);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const data = new FormData(e.currentTarget);
    try {
      if (register)
        await api.post("/auth/register", {
          email: data.get("email"),
          password: data.get("password"),
          name: data.get("name"),
        });
      const body = new URLSearchParams({
        username: String(data.get("email")),
        password: String(data.get("password")),
      });
      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || "/api"}/auth/login`,
        { method: "POST", body },
      );
      const result = await response.json();
      if (!response.ok)
        throw new Error(
          typeof result.detail === "string"
            ? result.detail
            : "Unable to sign in",
        );
      localStorage.setItem("token", result.access_token);
      localStorage.setItem("refresh_token", result.refresh_token);
      setRegister(false);
      setSigned(true);
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Unable to connect. Check that the backend is running.",
      );
    } finally {
      setBusy(false);
    }
  }
  if (!ready)
    return (
      <div className="auth-loading" role="status">
        Opening OneJob…
      </div>
    );
  if (signed) return children;
  return (
    <main className="auth-layout">
      <section className="auth-story">
        <div className="brand">
          <BriefcaseBusiness />
          OneJob.
        </div>
        <div>
          <p className="eyebrow">LESS SEARCHING. MORE POSSIBILITY.</p>
          <h1>
            Your next chapter
            <br />
            starts here.
          </h1>
          <p>
            A thoughtful workspace for your job search, from the first shortlist
            to your next opportunity.
          </p>
          {[
            "Find roles with filters that work together",
            "Keep your shortlist in one place",
            "Prepare with your own resumes",
          ].map((x) => (
            <div className="auth-benefit" key={x}>
              <CheckCircle2 size={19} />
              {x}
            </div>
          ))}
        </div>
        <small>Built for the way you move forward.</small>
      </section>
      <section className="auth-form">
        <form onSubmit={submit}>
          <p className="eyebrow">WELCOME TO ONEJOB</p>
          <h2>{register ? "Make your next move" : "Good to see you again"}</h2>
          <p className="muted">
            {register
              ? "Create your personal job-search workspace."
              : "Sign in to pick up where you left off."}
          </p>
          {error && (
            <div role="alert" className="notice error">
              {error}
            </div>
          )}
          {register && (
            <label>
              Full name
              <input name="name" autoComplete="name" required maxLength={100} />
            </label>
          )}
          <label>
            Email address
            <input name="email" type="email" autoComplete="email" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete={register ? "new-password" : "current-password"}
              minLength={8}
              maxLength={72}
              required
            />
          </label>
          <button className="primary" disabled={busy}>
            {busy ? "Please wait…" : register ? "Create account" : "Sign in"}
          </button>
          <p className="muted">
            {register ? "Already have an account?" : "New to OneJob?"}{" "}
            <button
              type="button"
              className="text-button"
              onClick={() => {
                setRegister(!register);
                setError("");
              }}
            >
              {register ? "Sign in" : "Create an account"}
            </button>
          </p>
        </form>
      </section>
    </main>
  );
}
