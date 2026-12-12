"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  BriefcaseBusiness,
  Bookmark,
  FileText,
  Send,
  Search,
  CheckCircle2,
} from "lucide-react";
import { api } from "@/lib/api";
export default function Overview() {
  const [data, setData] = useState<any>(null),
    [error, setError] = useState("");
  async function load() {
    setError("");
    try {
      const [profile, jobs, resumes, applications, saved] = await Promise.all([
        api.get<any>("/preferences"),
        api.get<any>("/jobs/shortlist?page_size=4"),
        api.get<any>("/resumes"),
        api.get<any>("/applications/stats"),
        api.get<any>("/jobs?saved=true&page_size=1"),
      ]);
      setData({
        profile: profile.data,
        jobs: jobs.data,
        resumes: resumes.data,
        applications: applications.data,
        saved: saved.data.total,
      });
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to load your workspace",
      );
    }
  }
  useEffect(() => {
    load();
  }, []);
  if (error)
    return (
      <div className="empty-state" role="alert">
        <h1>Overview unavailable</h1>
        <p>{error}</p>
        <div className="target-actions">
          <Link className="primary" href="/jobs">
            Find jobs
          </Link>
          <Link className="secondary" href="/resumes">
            My résumés
          </Link>
          <button className="secondary" onClick={load}>
            Retry overview
          </button>
        </div>
      </div>
    );
  if (!data) return <div role="status" className="job-skeleton" />;
  const steps = [
    {
      title: "Complete your profile",
      detail: "The details that make every application yours.",
      href: "/settings",
      done: !!data.profile.name && !!data.profile.location,
    },
    {
      title: "Bring your experience",
      detail: "Upload a resume and check the extracted information.",
      href: "/resumes",
      done: data.resumes.length > 0,
    },
    {
      title: "Build a thoughtful shortlist",
      detail: "Save opportunities you want to explore.",
      href: "/jobs",
      done: data.saved > 0,
    },
  ];
  return (
    <div className="overview">
      <header className="page-heading">
        <div>
          <p className="eyebrow">YOUR CAREER WORKSPACE</p>
          <h1>Your job search</h1>
          <p className="muted">
            Welcome
            {data.profile.name ? `, ${data.profile.name.split(" ")[0]}` : ""}.
            Upload a résumé, choose a target, and review matching openings.
          </p>
        </div>
        <Link className="primary" href="/jobs">
          <Search size={16} />
          Find opportunities
        </Link>
      </header>
      <section className="overview-stats">
        {[
          {
            label: "Matching openings",
            value: data.jobs.total,
            icon: BriefcaseBusiness,
            href: "/jobs",
          },
          {
            label: "Saved for later",
            value: data.saved,
            icon: Bookmark,
            href: "/jobs?saved=true",
          },
          {
            label: "Your resumes",
            value: data.resumes.length,
            icon: FileText,
            href: "/resumes",
          },
          {
            label: "Submitted applications",
            value: data.applications.submitted,
            icon: Send,
            href: "/applications",
          },
        ].map((x) => (
          <Link href={x.href} className="stat-panel" key={x.label}>
            <x.icon size={20} />
            <strong>{x.value}</strong>
            <span>{x.label}</span>
          </Link>
        ))}
      </section>
      <div className="overview-columns">
        <section>
          <div className="section-heading">
            <h2>Your next steps</h2>
            <span>{steps.filter((s) => s.done).length} of 3 ready</span>
          </div>
          <div className="job-card">
            {steps.map((s) => (
              <Link className="onboarding-step" href={s.href} key={s.title}>
                <CheckCircle2 size={22} className={s.done ? "step-done" : ""} />
                <div>
                  <h3>{s.title}</h3>
                  <p>{s.detail}</p>
                </div>
                <span>{s.done ? "Ready" : "Start"}</span>
              </Link>
            ))}
          </div>
          <div className="editorial-note">
            <p className="eyebrow">A BETTER APPLICATION</p>
            <h2>Make the match meaningful.</h2>
            <p>
              Review the role, check the evidence in your resume, and prepare
              specific examples. A match score is a starting point—not a hiring
              prediction.
            </p>
            <Link className="secondary" href="/assistant">
              Open career assistant
            </Link>
          </div>
        </section>
        <section>
          <div className="section-heading">
            <h2>Jobs for your target</h2>
            <Link href="/jobs">See all</Link>
          </div>
          {data.jobs.items.length ? (
            data.jobs.items.map((j: any) => (
              <Link
                className="recent-opportunity"
                key={j.id}
                href={`/jobs/${j.id}`}
              >
                <span className="company-avatar">
                  {j.company.slice(0, 2).toUpperCase()}
                </span>
                <div>
                  <p>{j.company}</p>
                  <h3>{j.title}</h3>
                  <span>{j.location || "Location not specified"}</span>
                </div>
              </Link>
            ))
          ) : (
            <div className="job-card">
              <p className="muted">
                There are no current matches for this target. Review your
                preferences and source status in Find jobs.
              </p>
              <Link className="text-button" href="/jobs">
                Start exploring
              </Link>
            </div>
          )}
          <div className="workspace-tip">
            <strong>One place. A clearer search.</strong>
            <p>
              Saved jobs stay with your account. Use the application tracker to
              distinguish dry runs, confirmed submissions, and attempts that
              need review.
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}
