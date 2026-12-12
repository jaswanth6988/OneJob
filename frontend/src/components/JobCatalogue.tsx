"use client";
import { useEffect, useState, useRef, FormEvent } from "react";
import Link from "next/link";
import {
  Search,
  MapPin,
  Bookmark,
  SlidersHorizontal,
  X,
  RefreshCw,
  BriefcaseBusiness,
  Building2,
  Clock,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { api } from "@/lib/api";
type Job = {
  _id?: string;
  id?: string;
  title: string;
  company: string;
  location?: string;
  remote_type: string;
  salary_range?: string;
  seniority_level?: string;
  skills_required: string[];
  source_name: string;
  discovered_at: string;
  score: number;
};
type Filters = Record<string, string>;
const defaults: Filters = {
  search: "",
  location: "",
  company: "",
  skills: "",
  source: "",
  remote_type: "",
  seniority: "",
  industry: "",
  posted_days: "",
  salary_only: "",
  saved: "",
  sort_by: "latest",
  min_score: "",
};
const labels: Record<string, string> = {
  search: "Keyword",
  location: "Location",
  company: "Company",
  skills: "Skills",
  source: "Source",
  remote_type: "Work mode",
  seniority: "Experience level",
  industry: "Industry",
  posted_days: "Discovered within",
  salary_only: "Salary disclosed",
  saved: "Saved jobs",
  min_score: "Minimum score",
};
export default function JobsPage() {
  const [filters, setFilters] = useState<Filters>(defaults),
    [initialized, setInitialized] = useState(false),
    [page, setPage] = useState(1),
    [jobs, setJobs] = useState<Job[]>([]),
    [total, setTotal] = useState(0),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [mobile, setMobile] = useState(false),
    [refresh, setRefresh] = useState(0),
    [busy, setBusy] = useState(false);
  const [facets, setFacets] = useState<{
      sources: string[];
      seniority: string[];
      industries: string[];
    }>({ sources: [], seniority: [], industries: [] }),
    [saved, setSaved] = useState<string[]>([]),
    [saving, setSaving] = useState<string[]>([]),
    [searches, setSearches] = useState<{ name: string; filters: Filters }[]>(
      [],
    ),
    [account, setAccount] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    const read = () => {
      const q = new URLSearchParams(location.search);
      setFilters(
        Object.fromEntries(
          Object.keys(defaults).map((k) => [k, q.get(k) || defaults[k]]),
        ),
      );
      setPage(Math.max(1, Number(q.get("page")) || 1));
      setInitialized(true);
    };
    read();
    window.addEventListener("popstate", read);
    api
      .get<any>("/auth/me")
      .then((r) => {
        const id = r.data?._id || r.data?.id;
        setAccount(id);
        try {
          setSearches(
            JSON.parse(localStorage.getItem(`onejob-searches-${id}`) || "[]"),
          );
        } catch {}
      })
      .catch(() => {});
    return () => {
      window.removeEventListener("popstate", read);
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);
  useEffect(() => {
    api
      .get<any>("/jobs/facets")
      .then((r) => {
        setFacets(r.data);
        setSaved(r.data.saved_jobs || []);
      })
      .catch(() => {});
  }, [refresh]);
  useEffect(() => {
    if (!initialized) return;
    let active = true;
    setLoading(true);
    setError("");
    const q = new URLSearchParams();
    Object.entries(filters).forEach(([k, v]) => {
      if (v) q.set(k, v);
    });
    q.set("view", "all");
    q.set("page", String(page));
    q.set("page_size", "12");
    history.replaceState(null, "", `/jobs?${q}`);
    const timeout = setTimeout(() => {
      api
        .get<any>(`/jobs?${q}`)
        .then((r) => {
          if (active) {
            setJobs(r.data.items);
            setTotal(r.data.total);
          }
        })
        .catch((e) => {
          if (active) setError(e.message);
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 250);
    return () => {
      active = false;
      clearTimeout(timeout);
    };
  }, [filters, page, initialized, refresh]);
  const change = (key: string, value: string) => {
    setFilters((f) => ({ ...f, [key]: value }));
    setPage(1);
  };
  const reset = () => {
    setFilters(defaults);
    setPage(1);
  };
  async function toggleSave(id: string) {
    if (saving.includes(id)) return;
    setSaving((s) => [...s, id]);
    try {
      if (saved.includes(id)) {
        await api.delete(`/jobs/${id}/save`);
        setSaved((s) => s.filter((x) => x !== id));
        if (filters.saved) setRefresh((n) => n + 1);
      } else {
        await api.put(`/jobs/${id}/save`, {});
        setSaved((s) => [...s, id]);
      }
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "Unable to save job");
    } finally {
      setSaving((s) => s.filter((x) => x !== id));
    }
  }
  async function discover() {
    setBusy(true);
    setNotice("");
    try {
      const r = await api.post<any>("/jobs/crawl", {
        search: filters.search || null,
        location: filters.location || null,
      });
      setNotice(
        "Discovery queued. Existing jobs remain available while sources refresh.",
      );
      const start = Date.now();
      const poll = async () => {
        try {
          const state = await api.get<any>(`/jobs/crawl/status/${r.data}`);
          if (["SUCCESS", "PARTIAL"].includes(state.data)) {
            setBusy(false);
            setNotice(
              state.data === "PARTIAL"
                ? "Some sources refreshed. Others were unavailable."
                : "Discovery finished. Results refreshed.",
            );
            setRefresh((n) => n + 1);
          } else if (["FAILURE", "REVOKED"].includes(state.data)) {
            setBusy(false);
            setNotice(
              "Discovery failed. Check source credentials and the worker.",
            );
          } else if (Date.now() - start > 120000) {
            setBusy(false);
            setNotice(
              "Discovery is still queued or running. Refresh results later; check that the worker is running.",
            );
          } else timer.current = setTimeout(poll, 3000);
        } catch {
          setBusy(false);
          setNotice(
            "Could not check discovery status. Try refreshing results.",
          );
        }
      };
      timer.current = setTimeout(poll, 3000);
    } catch (e) {
      setBusy(false);
      setNotice(e instanceof Error ? e.message : "Discovery unavailable");
    }
  }
  function saveSearch() {
    if (!account) return;
    const name = [filters.search || "All roles", filters.location]
      .filter(Boolean)
      .join(" · ");
    const next = [
      { name, filters },
      ...searches.filter(
        (s) => JSON.stringify(s.filters) !== JSON.stringify(filters),
      ),
    ].slice(0, 8);
    setSearches(next);
    localStorage.setItem(`onejob-searches-${account}`, JSON.stringify(next));
    setNotice(
      "Search saved in this browser. This does not create email alerts.",
    );
  }
  const select = (key: string, values: [string, string][]) => (
    <label className="filter-field" key={key}>
      {labels[key]}
      <select
        value={filters[key]}
        onChange={(e) => change(key, e.target.value)}
      >
        <option value="">Any</option>
        {values.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    </label>
  );
  const active = Object.entries(filters).filter(
    ([k, v]) => v && k !== "sort_by",
  );
  const pages = Math.ceil(total / 12);
  return (
    <div className="discovery">
      <header className="page-heading">
        <div>
          <p className="eyebrow">ALL OPENINGS</p>
          <h1>
            Find your kind of work<span>.</span>
          </h1>
          <p className="muted">
            Search all imported listings or return to your personal shortlist.
          </p>
        </div>
        <button className="secondary" disabled={busy} onClick={discover}>
          <RefreshCw size={16} className={busy ? "animate-spin" : ""} />
          {busy ? "Discovering…" : "Discover new jobs"}
        </button>
      </header>
      <Link className="text-button" href="/jobs">
        Back to my shortlist
      </Link>
      <form
        className="search-bar"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          setRefresh((n) => n + 1);
        }}
      >
        <label>
          <Search size={20} />
          <input
            aria-label="Job title, company or skill"
            value={filters.search}
            onChange={(e) => change("search", e.target.value)}
            placeholder="Job title, company or skill"
          />
        </label>
        <label>
          <MapPin size={20} />
          <input
            aria-label="Location"
            value={filters.location}
            onChange={(e) => change("location", e.target.value)}
            placeholder="City, country or region"
          />
        </label>
        <button className="primary">Search jobs</button>
      </form>
      <div className="search-shortcuts">
        <span>Explore</span>
        {["React", "Python", "Software Engineer", "Data Analyst"].map((x) => (
          <button key={x} onClick={() => change("search", x)}>
            {x}
          </button>
        ))}
        <button
          onClick={() => change("saved", filters.saved ? "" : "true")}
          aria-pressed={!!filters.saved}
        >
          <Bookmark size={14} />
          Your saved jobs ({saved.length})
        </button>
      </div>
      {notice && (
        <div className="notice" role="status">
          {notice}
          <button aria-label="Dismiss message" onClick={() => setNotice("")}>
            <X size={16} />
          </button>
        </div>
      )}
      <div className="jobs-layout">
        <aside className={`filter-panel ${mobile ? "is-open" : ""}`}>
          <div className="filter-heading">
            <h2>
              <SlidersHorizontal size={17} />
              All filters
            </h2>
            <button className="text-button" onClick={reset}>
              Reset
            </button>
          </div>
          <p className="filter-help">Combine filters to narrow your search.</p>
          {select("remote_type", [
            ["REMOTE", "Remote"],
            ["HYBRID", "Hybrid"],
            ["ONSITE", "On-site"],
            ["UNKNOWN", "Not specified"],
          ])}
          {select("posted_days", [
            ["1", "Last 24 hours"],
            ["3", "Last 3 days"],
            ["7", "Last 7 days"],
            ["30", "Last 30 days"],
          ])}
          {select("min_score", [
            ["85", "85%+ AI match"],
            ["90", "90%+ AI match"],
            ["75", "75%+ AI match"],
          ])}
          {select(
            "seniority",
            facets.seniority.map((x) => [x, x]),
          )}
          {["company", "skills"].map((k) => (
            <label key={k} className="filter-field">
              {labels[k]}
              <input
                value={filters[k]}
                onChange={(e) => change(k, e.target.value)}
                placeholder={
                  k === "skills"
                    ? "React, Python (all required)"
                    : "Company name"
                }
              />
            </label>
          ))}
          {select(
            "source",
            facets.sources.map((x) => [x, x]),
          )}
          {select(
            "industry",
            facets.industries.map((x) => [x, x]),
          )}
          <label className="checkbox-field">
            <input
              type="checkbox"
              checked={!!filters.salary_only}
              onChange={(e) =>
                change("salary_only", e.target.checked ? "true" : "")
              }
            />
            Salary disclosed
          </label>
          <p className="filter-help">
            Experience and salary depend on what each source provides.
          </p>
          <button
            className="secondary full"
            onClick={saveSearch}
            disabled={!account}
          >
            <Bookmark size={16} />
            Save this search
          </button>
          {searches.length > 0 && (
            <div className="saved-searches">
              <h3>Saved searches</h3>
              {searches.map((s, i) => (
                <div key={i}>
                  <button
                    onClick={() => {
                      setFilters(s.filters);
                      setPage(1);
                    }}
                  >
                    {s.name}
                  </button>
                  <button
                    aria-label={`Delete saved search ${s.name}`}
                    onClick={() => {
                      const next = searches.filter((_, n) => n !== i);
                      setSearches(next);
                      localStorage.setItem(
                        `onejob-searches-${account}`,
                        JSON.stringify(next),
                      );
                    }}
                  >
                    <X size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </aside>
        <section className="results" aria-label="Job results">
          <div className="results-toolbar">
            <div>
              <h2>
                {loading
                  ? "Finding opportunities…"
                  : error
                    ? "Results unavailable"
                    : `${total.toLocaleString()} opportunities`}
              </h2>
              <p className="muted">
                {filters.saved
                  ? "Your saved shortlist"
                  : "Find a role worth your next step"}
              </p>
            </div>
            <div>
              <button
                className="mobile-filter secondary"
                onClick={() => setMobile(!mobile)}
                aria-expanded={mobile}
              >
                <SlidersHorizontal size={16} />
                Filters
              </button>
              <label className="sort-label">
                Sort by
                <select
                  aria-label="Sort jobs"
                  value={filters.sort_by}
                  onChange={(e) => change("sort_by", e.target.value)}
                >
                  <option value="score">Personal AI score</option>
                  <option value="latest">Newest discovered</option>
                  <option value="oldest">Oldest discovered</option>
                  <option value="company">Company A–Z</option>
                </select>
              </label>
            </div>
          </div>
          {active.length > 0 && (
            <div className="filter-chips">
              {active.map(([k, v]) => (
                <button
                  key={k}
                  onClick={() => change(k, "")}
                  aria-label={`Remove ${labels[k] || k} filter`}
                >
                  {labels[k] || k}: {v === "true" ? "Yes" : v}
                  <X size={13} />
                </button>
              ))}
              <button onClick={reset}>Clear all</button>
            </div>
          )}
          {error ? (
            <div className="empty-state" role="alert">
              <h3>We couldn’t load your jobs</h3>
              <p>{error}</p>
              <button
                className="primary"
                onClick={() => setRefresh((n) => n + 1)}
              >
                Try again
              </button>
            </div>
          ) : loading ? (
            <div aria-label="Loading jobs" role="status">
              {[1, 2, 3].map((x) => (
                <div className="job-skeleton" key={x} />
              ))}
            </div>
          ) : jobs.length === 0 ? (
            <div className="empty-state">
              <Search size={36} />
              <h3>
                {filters.saved
                  ? "Your shortlist starts here"
                  : "No roles match these filters yet"}
              </h3>
              <p>
                {filters.saved
                  ? "Save interesting jobs to find them here."
                  : "Try a broader title or location, remove a filter, or discover new jobs."}
              </p>
              <button className="primary" onClick={reset}>
                Explore all jobs
              </button>
            </div>
          ) : (
            <div className="job-list">
              {jobs.map((job) => {
                const id = job._id || job.id || "";
                return (
                  <article className="job-card" key={id}>
                    <div className="job-card-top">
                      <div className="company-avatar">
                        {job.company.slice(0, 2).toUpperCase()}
                      </div>
                      <div className="job-title">
                        <p>{job.company}</p>
                        <Link href={`/jobs/${id}`}>
                          <h3>{job.title}</h3>
                        </Link>
                      </div>
                      <button
                        className={`save-button ${saved.includes(id) ? "saved" : ""}`}
                        aria-label={`${saved.includes(id) ? "Unsave" : "Save"} ${job.title}`}
                        aria-pressed={saved.includes(id)}
                        disabled={saving.includes(id)}
                        onClick={() => toggleSave(id)}
                      >
                        <Bookmark
                          size={20}
                          fill={saved.includes(id) ? "currentColor" : "none"}
                        />
                      </button>
                    </div>
                    <div className="job-meta">
                      <span>
                        <MapPin size={15} />
                        {job.location || "Location not specified"}
                      </span>
                      <span>
                        <Building2 size={15} />
                        {job.remote_type === "UNKNOWN"
                          ? "Work mode not specified"
                          : job.remote_type.toLowerCase()}
                      </span>
                      {job.seniority_level && (
                        <span>
                          <BriefcaseBusiness size={15} />
                          {job.seniority_level}
                        </span>
                      )}
                    </div>
                    <p className="salary">
                      {job.salary_range || "Salary not disclosed"}
                    </p>
                    <div className="skill-tags">
                      {(job.skills_required || []).slice(0, 5).map((s) => (
                        <button key={s} onClick={() => change("skills", s)}>
                          {s}
                        </button>
                      ))}
                    </div>
                    <footer>
                      <span>
                        <Clock size={14} />
                        Discovered{" "}
                        {new Date(job.discovered_at).toLocaleDateString(
                          undefined,
                          { month: "short", day: "numeric" },
                        )}
                        <span className="source-name">
                          via {job.source_name}
                        </span>
                      </span>
                      <Link href={`/jobs/${id}`} className="details-link">
                        View opportunity
                      </Link>
                    </footer>
                  </article>
                );
              })}
            </div>
          )}
          {!loading && !error && pages > 1 && (
            <nav className="pagination" aria-label="Result pages">
              <button
                className="secondary"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                <ChevronLeft size={16} />
                Previous
              </button>
              <span>
                Page {page} of {pages}
              </span>
              <button
                className="secondary"
                disabled={page >= pages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
                <ChevronRight size={16} />
              </button>
            </nav>
          )}
        </section>
      </div>
    </div>
  );
}
