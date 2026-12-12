"use client";
import { useState } from "react";
import { MapPin } from "lucide-react";

type Props = {company:string;location?:string;remote_type:string;is_demo:boolean};

export default function EmployerMap({company,location,remote_type,is_demo}:Props) {
  const [open,setOpen]=useState(false);
  if (is_demo || remote_type==="REMOTE" || !location || /^(india|worldwide|remote|unknown)$/i.test(location.trim()) || /unknown company/i.test(company)) return null;
  const query=encodeURIComponent(company+", "+location);
  const key=process.env.NEXT_PUBLIC_GOOGLE_MAPS_KEY;
  return <section className="job-card">
    <h2 className="flex gap-2 font-semibold"><MapPin size={19}/> Employer location</h2>
    <p className="muted my-3">{company} · {location}</p>
    <p className="text-sm mb-4">Search by company and advertised location. Confirm the office address with the employer before travelling.</p>
    <div className="flex flex-wrap gap-3">
      {key && <button className="secondary" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?"Hide map":"Show map"}</button>}
      <a className="text-button" href={"https://www.google.com/maps/search/?api=1&query="+query} target="_blank" rel="noopener noreferrer">Open in Google Maps ↗</a>
    </div>
    {open && key && <iframe title={"Map search for "+company} className="w-full mt-4 rounded-xl" height="320" loading="lazy" referrerPolicy="strict-origin-when-cross-origin" src={"https://www.google.com/maps/embed/v1/search?key="+encodeURIComponent(key)+"&q="+query}/>}
  </section>;
}
