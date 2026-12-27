"use client";
import { FormEvent, useState } from "react";
import { api } from "@/lib/api";

type Comparison = {batches:number[]; level:string; shared:string[]; other:string[]; resume:string; minimum:number|null};
function slug(value:string) {
  return value.trim().toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");
}

export default function BoardSearch({roles,locations,resumeId}:{resumeId?:string;roles:string[];locations:string[]}) {
  const role=roles[0]||"graduate";
  const city=locations[0]||"India";
  const linkedin=new URLSearchParams({keywords:role,location:city,sortBy:"DD",f_TPR:"r604800"});
  const naukri=slug(role)+"-jobs-in-"+slug(city);
  const [result,setResult]=useState<Comparison|null>(null);
  const [message,setMessage]=useState("");
  const [busy,setBusy]=useState(false);
  async function compare(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields=new FormData(event.currentTarget);
    setBusy(true); setMessage(""); setResult(null);
    try {
      const response=await api.post<{data:Comparison}>("/jobs/compare",{...Object.fromEntries(fields),resume_id:resumeId || undefined});
      setResult(response.data);
    } catch(error) {
      setMessage(error instanceof Error?error.message:"Unable to compare. Try again.");
    } finally {setBusy(false)}
  }
  return <details className="job-card mb-5">
    <summary className="font-semibold cursor-pointer">Find and compare jobs from LinkedIn or Naukri</summary>
    <p className="my-3 muted">Search for {role} in {city}. Sign in and complete any CAPTCHA on the job board, then paste the listing here to compare it privately.</p>
    <div className="flex flex-wrap gap-3">
      <a className="secondary" target="_blank" rel="noopener noreferrer" href={"https://www.linkedin.com/jobs/search/?"+linkedin}>LinkedIn ↗</a>
      <a className="secondary" target="_blank" rel="noopener noreferrer" href={"https://www.naukri.com/"+naukri}>Naukri ↗</a>
    </div>
    <form className="grid gap-3 mt-4" onSubmit={compare} onChange={()=>{setResult(null);setMessage("")}}>
      <fieldset disabled={busy} className="grid gap-3">
        <label className="filter-field">Job title<input required name="title" maxLength={200}/></label>
        <label className="filter-field">Job description<textarea required name="description" maxLength={30000} rows={5} className="bg-transparent border rounded-lg p-3"/></label>
        <button className="primary justify-self-start">{busy?"Comparing…":"Compare with my résumé"}</button>
      </fieldset>
    </form>
    {message&&<p role="alert" className="notice">{message}</p>}
    {result&&<div role="status" className="mt-4 grid gap-2">
      <strong>{result.level}{result.minimum!==null?" · Minimum mentioned: "+result.minimum+" years":""}</strong>
      <p>Graduation years mentioned · {result.batches?.join(", ") || "Unspecified"}</p>
      <p>Skills also found in {result.resume} · {result.shared.join(", ")||"No shared skills detected"}</p>
      <p>Other skills mentioned · {result.other.join(", ")||"None detected"}</p>
      <p className="muted">Review the full requirements and apply on the original job board.</p>
    </div>}
  </details>;
}
