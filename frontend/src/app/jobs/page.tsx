"use client";
import { FormEvent, Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { Bookmark, Check, RefreshCw } from "lucide-react";
import BoardSearch from "@/components/BoardSearch";
import JobCatalogue from "@/components/JobCatalogue";
import { api } from "@/lib/api";

type Opening = {
  id: string;
  title: string;
  company: string;
  source: string;
  reason: string;
  demo: boolean;
  checked_at: string | null;
  apply_url: string | null;
  other_skills: string[];
  shared_skills: string[];
  batches: number[];
  skill_count: number;
  limited_detail: boolean;
  posted_at: string | null;
};
type Shortlist = {
  items: Opening[];
  total: number;
  inventory: number;
  roles: string[];
  locations: string[];
  experience: string;
  remote_india: boolean;
  resume: string | null;
};
type Target = {
  role: string;
  location: string;
  experience: string;
  remote: boolean;
};
type Source = {
  source: string;
  state: string;
  fetched?: number;
  added?: number;
  updated?: number;
};
type Report = { state: string; completed_at?: string; sources: Source[] };
type Result<T> = { data: T };
const bands = [
  ["early", "Fresher / 0–2 years, including internships"],
  ["fresher", "Freshers / no prior experience"],
  ["intern", "Internships only"],
  ["experienced", "Experienced roles"],
  ["unknown", "Experience unspecified"],
  ["any", "Any experience"],
];
const values = (input: string) =>
  input
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);

function MyJobs({ resumeId }: { resumeId: string }) {
  const [target, setTarget] = useState<Target>({
    role: "",
    location: "",
    experience: "early",
    remote: false,
  });
  const [data, setData] = useState<Shortlist | null>(null);
  const [minSkills, setMinSkills] = useState(0);
  const [batch, setBatch] = useState("");
  const thisYear = new Date().getFullYear();
  const [days, setDays] = useState("");
  const [order, setOrder] = useState("recommended");
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<string[]>([]);
  const [pending, setPending] = useState<string[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [task, setTask] = useState("");
  const [starting, setStarting] = useState(false);
  const [loadedTarget, setLoadedTarget] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api
      .get<Result<Shortlist>>(`/jobs/shortlist?${resumeId ? "resume_id=" + encodeURIComponent(resumeId) + "&" : ""}page=${page}&min_skills=${minSkills}${batch ? "&batch=" + batch : ""}&order=${order}${days ? "&posted_days=" + days : ""}`)
      .then(({ data: result }) => {
        if (!active) return;
        setData(result);
        if (!loadedTarget) {
          setTarget({
            role: result.roles.join(", "),
            location: result.locations.join(", "),
            experience: result.experience,
            remote: result.remote_india,
          });
          setLoadedTarget(true);
        }
      })
      .catch((e) => {
        if (active) { setData(null); setError(e.message); }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [page, refresh, days, order, minSkills, batch]);

  useEffect(() => {
    let active = true;
    api
      .get<Result<{ saved_jobs: string[] }>>("/jobs/facets")
      .then((r) => {
        if (active) setSaved(r.data.saved_jobs);
      })
      .catch(() => {});
    api
      .get<Result<Report>>("/jobs/discovery/latest")
      .then((r) => {
        if (active) setReport(r.data);
      })
      .catch(() => {
        if (active) setReport(null);
      });
    return () => {
      active = false;
    };
  }, [refresh]);

  useEffect(() => {
    if (!task) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const start = Date.now();
    async function poll() {
      try {
        const { data: state } = await api.get<Result<string>>(
          "/jobs/crawl/status/" + task,
        );
        if (!active) return;
        if (["SUCCESS", "PARTIAL", "FAILURE", "REVOKED"].includes(state)) {
          setNotice(
            state === "SUCCESS"
              ? "Sources refreshed."
              : state === "PARTIAL"
                ? "Some sources refreshed. See source status for details."
                : "Refresh failed. Previously imported openings remain available.",
          );
          setRefresh((n) => n + 1);
          setTask("");
        } else if (Date.now() - start > 150000) {
          setNotice(
            "Discovery is still pending. Check source status again later.",
          );
          setTask("");
        } else timer = setTimeout(poll, 2000);
      } catch (e) {
        if (active) {
          setNotice((e as Error).message);
          setTask("");
        }
      }
    }
    poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [task]);

  async function updateTarget(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await api.put("/preferences", {
        preferred_roles: values(target.role),
        preferred_locations: values(target.location),
        experience_target: target.experience,
        include_remote_india: target.remote,
      });
      setPage(1);
      setRefresh((n) => n + 1);
      if (report?.state === "demo") setNotice("Search preferences saved.");
      else await discover();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function discover() {
    setStarting(true);
    setNotice("");
    try {
      const result = await api.post<Result<string>>("/jobs/crawl", {});
      setTask(result.data);
      setNotice("Checking job sources…");
    } catch (e) {
      setNotice((e as Error).message);
    } finally {
      setStarting(false);
    }
  }

  async function toggle(id: string) {
    setPending((p) => [...p, id]);
    try {
      if (saved.includes(id)) {
        await api.delete("/jobs/" + id + "/save");
        setSaved((p) => p.filter((x) => x !== id));
      } else {
        await api.put("/jobs/" + id + "/save", {});
        setSaved((p) => [...p, id]);
      }
    } catch (e) {
      setNotice((e as Error).message);
    } finally {
      setPending((p) => p.filter((x) => x !== id));
    }
  }

  return (
    <div className="student-jobs">
      <header className="page-heading">
        <div>
          <h1>Find jobs</h1>
          <p className="muted">
            {data?.resume
              ? "Ranked using " + data.resume + "."
              : "Choose a target to start. Upload a résumé to rank openings by your skills."}
          </p>
        </div>
        {resumeId && <Link className="secondary" href="/jobs">Use latest résumé</Link>}
        <Link className="secondary" href="/resumes">
          My résumés
        </Link>
      </header>
      {report?.state === "demo" && (
        <p className="notice">
          Demo workspace · sample employers and openings. Data resets on
          restart.
        </p>
      )}
      <form onSubmit={updateTarget} className="target-panel">
        <h2>Your search preferences</h2>
        <div className="target-fields">
          <label>
            Target role
            <input
              placeholder="e.g. Software Engineer, Data Analyst"
              value={target.role}
              onChange={(e) => setTarget({ ...target, role: e.target.value })}
            />
          </label>
          <label>
            City or country
            <input
              placeholder="e.g. Hyderabad"
              value={target.location}
              onChange={(e) =>
                setTarget({ ...target, location: e.target.value })
              }
            />
          </label>
          <label>
            Experience
            <select
              value={target.experience}
              onChange={(e) =>
                setTarget({ ...target, experience: e.target.value })
              }
            >
              {bands.map(([v, n]) => (
                <option key={v} value={v}>
                  {n}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="target-actions">
          <label>
            <input
              type="checkbox"
              checked={target.remote}
              onChange={(e) =>
                setTarget({ ...target, remote: e.target.checked })
              }
            />{" "}
            Also include remote jobs open to India
          </label>
          <button className="primary" disabled={saving || starting || !!task || !loadedTarget}>
            {task || starting ? "Checking sources…" : saving ? "Saving…" : "Show my matches"}
          </button>
        </div>
      </form>
      {notice && (
        <p role="status" className="notice">
          {notice}
        </p>
      )}
      {error && (
        <p role="alert" className="notice">
          {error}{" "}
          <button
            className="text-button"
            onClick={() => setRefresh((n) => n + 1)}
          >
            Retry
          </button>
        </p>
      )}
      {data && <BoardSearch resumeId={resumeId} roles={data.roles} locations={data.locations}/>}
      <section aria-label="Matching openings">
        <div className="results-toolbar">
          <div>
            <h2 aria-live="polite">
              {loading
                ? "Finding matches…"
                : data
                  ? data.total + " matching openings"
                  : "Shortlist unavailable"}
            </h2>
            {data && (
              <p className="muted">
                {[
                  data.roles.join(", ") || "All roles",
                  data.locations.join(", ") || "All locations",
                  bands.find(([v]) => v === data.experience)?.[1],
                ].join(" · ")}
              </p>
            )}
          </div>
          {report?.state !== "demo" && (
            <button
              className="secondary"
              disabled={saving || starting || !!task || !loadedTarget}
              onClick={updateTarget}
            >
              <RefreshCw size={15} />
              {task ? "Refreshing…" : "Refresh sources"}
            </button>
          )}
        </div>
        <div className="target-fields">
          <label>Posted within
            <select value={days} onChange={(e) => { setDays(e.target.value); setPage(1); }}>
              <option value="">Any time, including undated</option>
              <option value="1">Last 24 hours</option>
              <option value="7">Last 7 days</option>
              <option value="30">Last 30 days</option>
            </select>
          </label>
          <label>Sort openings
            <select value={order} onChange={(e) => { setOrder(e.target.value); setPage(1); }}>
              <option value="recommended">Skill fit, then recency</option>
              <option value="newest">Newest first</option>
            </select>
          </label>
          <label>Graduation year
            <select value={batch} onChange={(e) => { setBatch(e.target.value); setPage(1); }}>
              <option value="">All, including unspecified</option>
              {[1, 0, -1, -2, -3, -4, -5].map(offset => (
                <option key={offset} value={thisYear + offset}>{thisYear + offset} explicitly mentioned</option>
              ))}
            </select>
          </label>
          {(data?.resume || minSkills > 0) && (
            <label>Shared résumé skills
              <select value={minSkills} onChange={(e) => { setMinSkills(Number(e.target.value)); setPage(1); }}>
                <option value={0}>Any overlap, including none</option>
                {[1, 2, 3, 5].map(n => <option key={n} value={n}>At least {n}</option>)}
              </select>
            </label>
          )}
        </div>
        {batch && <p className="muted">Showing explicit batch mentions only. Check degree, exclusions and fees with the employer.</p>}
        {(batch || minSkills > 0 || days) && (
          <button className="secondary" onClick={() => {
            setBatch(""); setMinSkills(0); setDays(""); setPage(1);
          }}>Clear result filters</button>
        )}
        {days && <p className="muted">Only listings with a publication date are included.</p>}
        {!loading && data && !data.items.length && (
          <div className="empty-state">
            <h3>
              {data.inventory
                ? "No openings match this target yet"
                : "No current openings in the catalogue yet"}
            </h3>
            {days && <button className="secondary" onClick={() => { setPage(1); setDays(""); }}>Show all dates</button>}
            <p>
              {data.inventory
                ? (minSkills || batch || days) ? "Clear result filters to include jobs with incomplete information." : "Try removing a role or city, or include India-eligible remote work."
                : "Refresh sources to check employer boards."}
            </p>
          </div>
        )}
        {!loading &&
          data?.items.map((job) => (
            <article className="job-card" key={job.id}>
              <div className="job-card-top">
                <div className="job-title">
                  <p>{job.company}</p>
                  <Link href={"/jobs/" + job.id}>
                    <h3>{job.title}</h3>
                  </Link>
                </div>
                <button
                  className="save-button"
                  aria-label={
                    (saved.includes(job.id) ? "Unsave " : "Save ") + job.title
                  }
                  aria-pressed={saved.includes(job.id)}
                  disabled={pending.includes(job.id)}
                  onClick={() => toggle(job.id)}
                >
                  {saved.includes(job.id) ? <Check /> : <Bookmark />}
                </button>
              </div>
              <p className="match-reason">{job.reason}</p>
              {!!job.batches?.length && <p>Graduation years mentioned · {job.batches.join(", ")}</p>}
              {data?.resume && job.skill_count > 0 && (
                <p className="muted">{job.shared_skills.length} of {job.skill_count} detected skills on your résumé</p>
              )}
              {job.other_skills.length > 0 && <p>Other skills mentioned · {job.other_skills.join(", ")}</p>}
              {job.limited_detail && <p>Limited details. Check eligibility on the original listing.</p>}
              <footer style={{ flexWrap: "wrap", gap: 12 }}>
                <span>
                  {job.source} · {job.posted_at ? "Posted " + new Date(job.posted_at).toLocaleDateString("en-IN") : "Posting date unknown"}
                  {job.checked_at
                    ? " · Last seen " +
                      new Date(job.checked_at).toLocaleDateString()
                    : ""}
                </span>
                {job.apply_url && <a className="details-link" href={job.apply_url} target="_blank" rel="noopener noreferrer">Apply on source ↗</a>}
                <Link className="details-link" href={"/jobs/" + job.id}>
                  View opening
                </Link>
              </footer>
            </article>
          ))}
        {data && data.total > 12 && (
          <nav className="pagination">
            <button
              className="secondary"
              disabled={page === 1 || loading}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </button>
            <span>Page {page}</span>
            <button
              className="secondary"
              disabled={page * 12 >= data.total || loading}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
          </nav>
        )}
      </section>
      <div className="target-actions">
        <Link className="text-button" href="/jobs?view=all">
          Browse all openings and advanced filters
        </Link>
        <Link className="text-button" href="/jobs?saved=true">
          Saved jobs
        </Link>
      </div>
      {report && report.state !== "demo" && (
        <details className="source-status">
          <summary>
            Source status ·{" "}
            {report.state === "never" ? "awaiting first import" : report.state}
          </summary>
          <p>
            {report.completed_at
              ? "Last completed " +
                new Date(report.completed_at).toLocaleString()
              : "No import has completed yet."}
          </p>
          <ul>
            {report.sources.map((s) => (
              <li key={s.source}>
                {s.source} · {s.state}
                {s.fetched !== undefined
                  ? " · " +
                    s.fetched +
                    " fetched, " +
                    s.added +
                    " new, " +
                    s.updated +
                    " refreshed"
                  : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
function JobsRoute() {
  const query = useSearchParams();
  const resumeId = query.get("resume") || "";
  return query.size && !resumeId ? <JobCatalogue /> : <MyJobs key={resumeId} resumeId={resumeId} />;
}
export default function JobsPage() {
  return (
    <Suspense fallback={<p>Loading jobs…</p>}>
      <JobsRoute />
    </Suspense>
  );
}
