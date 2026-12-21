import {useState,useRef} from "react";
import {APP,topics,scoreText,dateLabel,profileLabel,scoreCoverage} from "./data.js";
import {Underline} from "./Shared.jsx";

function Score({value}) {
  if (!Number.isFinite(value)) return <p className="text-lg font-medium">Overall score unavailable</p>;
  return <div className="flex flex-col-reverse items-center gap-3 sm:flex-row sm:gap-[3vw] pr-1 sm:pr-[2vw]">
    <span className="font-serif font-semibold text-lg sm:text-[clamp(1.4rem,2vw,1.9rem)] tracking-tight">Overall score</span>
    <div className="relative whitespace-nowrap font-serif leading-none tracking-[-.07em] text-[clamp(2.7rem,10vw,7rem)] pt-[.15em] font-bold">
      <svg viewBox="0 0 300 132" preserveAspectRatio="none" aria-hidden="true" className="absolute w-[132%] h-[114%] -left-[16%] -top-[8%] fill-none stroke-blue stroke-[2.2]">
        <path d="M252 13C191 -10 7 1 4 69C1 149 287 149 296 63C300 28 260 14 219 11" strokeLinecap="round"/>
      </svg>
      {value}<span className="font-medium text-[.43em] tracking-[-.04em] ml-1">/100</span>
    </div>
  </div>;
}

function Priorities({list}) {
  if (!list.length) return null;
  return <section aria-labelledby="priorities" className="border-t border-ink py-5 grid items-baseline gap-x-8 gap-y-3 lg:grid-cols-[auto_1fr]">
    <h2 id="priorities" className="label">Priority edits</h2>
    <ol className="list-decimal pl-6 sm:pl-8 marker:text-blue marker:font-bold space-y-3 text-lg sm:text-xl lg:text-2xl leading-snug">
      {list.map((text,i)=><li className="pl-1 sm:pl-2 first:font-bold [overflow-wrap:anywhere]" key={i}>{text}</li>)}
    </ol>
  </section>;
}

function Coverage({report}) {
  const {count,missing}=scoreCoverage(report.sections);
  return <section aria-label="Scoring details" className="border-y border-ink py-4 flex flex-wrap justify-between gap-x-8 gap-y-1 text-base sm:text-lg">
    <p><strong>{count} of {topics.length} sections scored.</strong>{" "}
      {report.rubric_version>=2 && (count ? "Only scored sections count toward your average." : "There was too little evidence for an overall score.")}
      {report.post_count>0 && ` This review includes ${report.post_count} original ${report.post_count===1?"post":"posts"}.`}
    </p>
    {missing.length>0 && <p><span className="font-semibold">Not evaluated</span> <span className="text-muted">{missing.join(", ")}</span></p>}
  </section>;
}

function SectionReader({sections,demo}) {
  const [index,setIndex]=useState(0);
  const [expanded,setExpanded]=useState(false);
  const focus=useRef(null);
  const [key,label,question]=topics[index];
  const current=sections[key]||{};
  const last=index===topics.length-1;
  function select(i) {
    setIndex(i);
    setExpanded(false);
    requestAnimationFrame(()=>{
      const heading=focus.current;
      if(!heading) return;
      heading.focus({preventScroll:true});
      if (heading.getBoundingClientRect().top<0 || window.innerWidth<768)
        heading.scrollIntoView({block:"start"});
    });
  }
  return <div className="pt-6 sm:pt-9 grid gap-y-7 md:grid-cols-[36%_64%]">
    <section className="md:border-r md:border-rule md:pr-[3vw]" aria-label="Section scores">
      <h2 className="subhead hidden md:block mb-3">Section scores</h2>
      <button className="flex w-full items-center justify-between border border-ink px-4 py-3 text-xl font-semibold md:hidden" aria-expanded={expanded} aria-controls="section-list" onClick={()=>setExpanded(!expanded)}>
        Section scores <span aria-hidden="true" className="text-2xl">{expanded?"−":"+"}</span>
      </button>
      <ul id="section-list" className={expanded?"":"hidden md:block"}>
        {topics.map(([name,title],i)=>{
          const score=sections[name]?.score;
          return <li key={name} className="border-b border-rule">
            <button aria-current={i===index?"true":undefined} onClick={()=>select(i)}
              className="w-full flex min-h-12 justify-between items-center gap-3 text-left py-2 text-[clamp(1.14rem,1.65vw,1.5rem)] leading-tight hover:text-blue">
              <span className={i===index?"font-bold text-blue underline underline-offset-4":"font-semibold"}>{title}</span>
              <span className={"font-serif text-right pt-1 "+(score==null?"italic text-base lg:text-xl":"tabular-nums")}>{scoreText(score)}</span>
            </button>
          </li>;
        })}
      </ul>
    </section>
    <article className="min-w-0 flex flex-col md:pl-[3vw]" aria-labelledby="section-heading">
      <p className="label">Section {String(index+1).padStart(2,"0")} / {String(topics.length).padStart(2,"0")}</p>
      <div className="mt-3 flex flex-wrap justify-between items-baseline gap-x-3">
        <h2 ref={focus} tabIndex={-1} className="font-bold text-[clamp(2.15rem,4.7vw,4.5rem)] tracking-[-.045em] leading-none scroll-mt-14 [overflow-wrap:anywhere]" id="section-heading">{label}</h2>
        <span className={current.score==null?"font-serif text-xl italic":"font-bold text-2xl sm:text-3xl lg:text-4xl"}>{scoreText(current.score)}</span>
      </div>
      <p className="mt-5 text-[clamp(1.2rem,2vw,1.75rem)] leading-[1.32] [overflow-wrap:anywhere] whitespace-pre-line">
        {current.reasoning || "No explanation was supplied for this section."}
      </p>
      {Number.isFinite(current.score) && <div className="my-7 sm:my-9">
        <h3 className="label">Question to consider</h3>
        <p className="mt-3 font-serif italic font-semibold tracking-[-.025em] text-[clamp(1.65rem,2.65vw,2.5rem)] leading-[1.13]">
          {key==="work_experience"?<>What <Underline>got easier</Underline> for the people using {demo?"your app":"your work"}?</>:question}
        </p>
      </div>}
      <div className="mt-auto pt-5 flex justify-between gap-3 border-t border-rule flex-wrap">
        {index>0 && <button className="link min-h-11" onClick={()=>select(index-1)}>Previous</button>}
        <button className="primary max-md:grow ml-auto text-xl min-h-13" onClick={()=>select(last?0:index+1)}>{last?"Start again":"Next: "+topics[index+1][1]}</button>
      </div>
    </article>
  </div>;
}

export default function Report({item,demo=false,actions}) {
  const {report}=item;
  return <main className="pb-12">
    {!demo && <nav className="flex flex-wrap items-center gap-4 pt-4 text-base sm:text-lg">
      <a className="link mr-auto" href={APP}>My reports</a>
      <a className="link" href={APP+"#new"}>New analysis</a>
      <button onClick={()=>actions.refresh(item)} disabled={!!actions.busy} className="secondary">Reanalyze</button>
    </nav>}
    {actions?.status}
    <section className="flex items-center justify-between gap-5 py-8 sm:py-11">
      <div className="min-w-0">
        <p className="label mb-3">{demo && <span className="sm:hidden">Sample report</span>}<span className={demo?"hidden sm:inline":""}>LinkedIn profile review</span></p>
        <h1 className="display text-[clamp(2rem,5.8vw,5.4rem)] [overflow-wrap:anywhere]">{demo?item.name:profileLabel(item.profile_url)}</h1>
        <time className="text-lg sm:text-xl" dateTime={item.created_at}>{demo?"Dec 18, 2026":dateLabel(item.created_at,true)}</time>
      </div>
      <Score value={report.overall_score}/>
    </section>
    <Priorities list={report.priority_improvements||[]}/>
    <Coverage report={report}/>
    <SectionReader sections={report.sections||{}} demo={demo}/>
    {!demo && <div className="mt-9 flex items-center justify-between gap-3 flex-wrap border-t border-ink pt-5">
      <span className="text-muted text-base">{report.rubric_version>=3 ?
        "Scores reflect the content available at review time." :
        "This report predates photo and post retrieval. Reanalyze to check for new content."}</span>
      <button disabled={!!actions.busy} className="underline text-danger font-semibold py-2" onClick={()=>actions.remove(item)}>Delete report</button>
    </div>}
  </main>;
}
