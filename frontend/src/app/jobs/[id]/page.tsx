"use client";

import { useState, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { ArrowLeft, Building, MapPin, Globe, Sparkles, ExternalLink, Clock, CheckCircle2, XCircle } from "lucide-react";
import EmployerMap from "@/components/EmployerMap";
import Link from "next/link";
import { api } from "@/lib/api";

export default function JobDetailPage() {
  const params = useParams();
  const router = useRouter();
  const [job, setJob] = useState<any>(null);
  const [loadError,setLoadError]=useState("");
  const [loading, setLoading] = useState(true);
  const [applying, setApplying] = useState(false);
  const [scoreError,setScoreError]=useState("");
  const [scoring, setScoring] = useState(false);
  const [applyMessage, setApplyMessage] = useState<string | null>(null);

  const handleAIApply = async (mode: 'DRY_RUN' | 'LIVE' = 'DRY_RUN') => {
    if (mode === 'DRY_RUN' && !window.confirm('Preview on the employer site? This fills fields and can upload your résumé. The final submit button is left untouched.')) return;
    if (mode === 'LIVE'  && !window.confirm('Submit a real application using your profile and resume? Review your details first.')) return;
    setApplying(true);
    setApplyMessage(null);
    try {
      const preflight = await api.get<any>(`/applications/preflight/${job._id}`);
      if (!preflight.data.ready) throw new Error(preflight.data.issues.join('. '));
      await api.applications.start(job._id, mode);
      setApplyMessage(`AI Auto-Application (${mode.replace('_', ' ')}) Started! Check Applications tab.`);
    } catch (e: any) {
      console.error(e);
      setApplyMessage(e.message || "Failed to start AI application.");
    } finally {
      setApplying(false);
    }
  };

  useEffect(() => {
    const fetchJob = async () => {
      try {
        const res = await api.get<any>(`/jobs/${params.id}`);
        setJob(res.data);
      } catch (e) {
        setLoadError(e instanceof Error ? e.message : "Could not load opening");
      } finally {
        setLoading(false);
      }
    };
    if (params.id) {
      fetchJob();
    }
  }, [params.id]);

  if (loading) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-8 w-1/3 bg-slate-800 rounded"></div>
        <div className="h-64 bg-slate-800/50 rounded-xl"></div>
      </div>
    );
  }

  if (!job) {
    return <div role="alert">{loadError || "Opening unavailable"} <Link href="/jobs">Back to Find jobs</Link></div>;
  }

  const getScoreColor = (score: number) => {
    if (score >= 80) return "text-emerald-400";
    if (score >= 60) return "text-yellow-400";
    if (score > 0) return "text-red-400";
    return "text-slate-400";
  };

  return (
    <div className="space-y-8 animate-in fade-in slide-in-from-bottom-4 duration-500 max-w-5xl mx-auto">
      <button
        onClick={() => router.back()}
        className="flex items-center text-sm font-medium text-slate-400 hover:text-slate-200 transition-colors"
      >
        <ArrowLeft className="w-4 h-4 mr-2" />
        Back to Jobs
      </button>

      {/* Header Card */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 relative overflow-hidden">
        <div className="absolute top-0 right-0 w-64 h-64 bg-blue-500/10 blur-3xl rounded-full -mr-32 -mt-32 pointer-events-none"></div>

        <div className="relative z-10 flex flex-col md:flex-row md:items-start justify-between gap-6">
          <div className="space-y-4">
            <div className="space-y-2">
              <h1 className="text-3xl font-bold text-white">{job.title}</h1>
              <div className="flex flex-wrap items-center gap-4 text-slate-400 text-sm">
                <span className="flex items-center">
                  <Building className="w-4 h-4 mr-1.5" />
                  {job.company}
                </span>
                {job.location && (
                  <span className="flex items-center">
                    <MapPin className="w-4 h-4 mr-1.5" />
                    {job.location}
                  </span>
                )}
                <span className="flex items-center">
                  <Globe className="w-4 h-4 mr-1.5" />
                  {job.remote_type}
                </span>
                <span className="flex items-center">
                  <Clock className="w-4 h-4 mr-1.5" />
                  {new Date(job.created_at).toLocaleDateString()}
                </span>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Badge variant="secondary" className="bg-slate-800 text-slate-300">
                {job.source_name}
              </Badge>
              {job.salary_range && (
                <Badge variant="outline" className="text-green-400 border-green-400/30">
                  {job.salary_range}
                </Badge>
              )}
              <Badge variant="outline" className="text-blue-400 border-blue-400/30">
                {job.status}
              </Badge>
            </div>
          </div>

          <div className="flex flex-col gap-3 min-w-[240px]">
            {job.is_demo ? <p className="notice">Sample opening. Applications are disabled in this demo.</p> : job.expires_at && new Date(job.expires_at).getTime() <= Date.now() ? <p className="notice">This opening has expired.</p> : <>
              {/^https?:\/\//i.test(job.apply_url || job.url || "") && <a className="primary" target="_blank" rel="noreferrer" href={job.apply_url || job.url}>Open employer application <ExternalLink size={16}/></a>}
              <button className="secondary" disabled={applying} onClick={async()=>{
                setApplying(true);
                try{await api.put("/applications/manual/"+job._id,{});setApplyMessage("Recorded as applied by you.")}
                catch(e){setApplyMessage(e instanceof Error?e.message:"Could not update tracker.")}
                finally{setApplying(false)}
              }}>I submitted this application</button>
              <details><summary>Assisted application</summary><p className="text-sm my-2">For sign-in, CAPTCHA or multi-step forms, open the employer application and finish in your browser.</p><div className="grid gap-2 mt-2">
              <button className="secondary" disabled={applying} onClick={()=>handleAIApply('DRY_RUN')}>Preview form filling</button>
              <button className="secondary" disabled={applying} onClick={()=>handleAIApply('LIVE')}>Submit using automation</button></div></details>
            </>}
            {applyMessage && (
              <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs text-center font-medium animate-in fade-in mt-1">
                {applyMessage}
                <br />
                <Link href="/applications" className="underline font-bold mt-1 inline-block text-white hover:text-blue-300">
                  Go to Tracker Dashboard ➔
                </Link>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Main Content */}
        <div className="lg:col-span-2 space-y-8">
          <EmployerMap {...job}/>
          <section className="bg-slate-900/50 border border-slate-800 rounded-2xl p-8">
            <h2 className="text-xl font-semibold text-white mb-6">Job Description</h2>
            <div
              className="prose prose-invert max-w-none text-slate-300 prose-a:text-blue-400 prose-headings:text-white"
              style={{ whiteSpace: "pre-wrap" }}
              children={job.description.replace(/<[^>]*>/g, " ")}
            />
          </section>
        </div>

        {/* AI Analysis Sidebar */}
        <div className="space-y-6">
          <Card className="bg-gradient-to-b from-slate-800/50 to-slate-900 border-slate-700 p-6 relative overflow-hidden">
            <div className="absolute top-0 right-0 p-4 opacity-10 pointer-events-none">
              <Sparkles className="w-24 h-24" />
            </div>

            <h3 className="flex items-center text-lg font-semibold text-white mb-6">
              <Sparkles className="w-5 h-5 mr-2 text-blue-400" />
              AI Match Analysis
            </h3>

            {job.match_result?.reason ? (
              <div className="space-y-6">
                <div className="text-center pb-6 border-b border-slate-700">
                  <div className={`text-5xl font-bold mb-2 ${getScoreColor(job.score)}`}>
                    {Math.round(job.score)}%
                  </div>
                  <p className="text-sm text-slate-400 font-medium">Match Score</p>
                </div>

                {job.match_result?.reason && (
                  <div className="text-sm text-slate-300 leading-relaxed bg-slate-900/50 p-4 rounded-lg border border-slate-700/50">
                    {`"${job.match_result.reason}"`}
                  </div>
                )}

                {job.match_result?.matched_skills?.length > 0 && (
                  <div>
                    <h4 className="text-sm font-medium text-emerald-400 mb-3 flex items-center">
                      <CheckCircle2 className="w-4 h-4 mr-2" />
                      Matched Skills
                    </h4>
                    <div className="flex flex-wrap gap-2">
                      {job.match_result.matched_skills.map((skill: string, i: number) => (
                        <Badge key={i} variant="outline" className="bg-emerald-400/10 text-emerald-400 border-emerald-400/20">
                          {skill}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}

                {job.match_result?.missing_skills?.length > 0 && (
                  <div>
                    <h4 className="text-sm font-medium text-red-400 mb-3 flex items-center">
                      <XCircle className="w-4 h-4 mr-2" />
                      Missing Skills
                    </h4>
                    <div className="flex flex-wrap gap-2">
                      {job.match_result.missing_skills.map((skill: string, i: number) => (
                        <Badge key={i} variant="outline" className="bg-red-400/10 text-red-400 border-red-400/20">
                          {skill}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="text-center py-8">
                <p className="text-slate-400 text-sm mb-4">This job hasn't been scored by the AI yet.</p>
                {scoreError && <p role="alert" className="notice">{scoreError}</p>}
                <button
                  onClick={async () => {
                    setScoring(true);setScoreError("");
                    try {
                      const res = await api.post<any>(`/jobs/${params.id}/score`, {});
                      setJob(res.data);
                    } catch(e) { setScoreError(e instanceof Error?e.message:"Analysis unavailable."); }
                    finally { setScoring(false); }
                  }}
                  disabled={scoring}
                  className="px-4 py-2 text-sm rounded-lg bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 transition-colors disabled:opacity-50 flex items-center justify-center mx-auto">
                  {scoring ? <Sparkles className="w-4 h-4 mr-2 animate-spin" /> : null}
                  {scoring ? "Scoring..." : "Run Analysis"}
                </button>
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
