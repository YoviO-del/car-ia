import {useState} from "react";
import {normalizeProfile,profileLabel,dateLabel,reportLink,scoreText,SAMPLE} from "./data.js";
import {Underline} from "./Shared.jsx";

function ProfileForm({items,actions}) {
  const [value,setValue]=useState("");
  const [invalid,setInvalid]=useState(false);
  function submit(e) {
    e.preventDefault();
    const url=normalizeProfile(value);
    if (!url) {
      setInvalid(true);
      e.currentTarget.elements.profile.focus();
      return;
    }
    setInvalid(false);
    actions.analyze(url,items);
  }
  return <form id="new" onSubmit={submit} className="mt-6 sm:mt-9" noValidate>
    <label htmlFor="profile" className="block mb-2 font-bold text-xl">LinkedIn profile URL</label>
    <div className="flex flex-col sm:flex-row gap-3">
      <div className="flex flex-1 items-center gap-3 border border-ink bg-white px-4 py-3 min-w-0 focus-within:outline-2 focus-within:outline-blue">
        <span aria-hidden="true" className="rounded-[2px] bg-blue text-white font-bold text-xl size-6 leading-6 text-center shrink-0">in</span>
        <input className="min-w-0 w-full outline-none focus-visible:outline-none text-lg sm:text-xl" id="profile" name="profile" type="url"
          autoComplete="url" autoCapitalize="none" spellCheck="false" aria-invalid={invalid} aria-describedby={invalid?"invalid-url":"profile-help"}
          placeholder="linkedin.com/in/yourname" value={value} disabled={!!actions.busy}
          onChange={e=>{setValue(e.target.value);setInvalid(false);}}/>
      </div>
      <button disabled={!!actions.busy} className="primary text-xl min-h-14" type="submit">Analyze profile</button>
    </div>
    {invalid && <p role="alert" id="invalid-url" className="mt-2 font-semibold text-danger">Use a link like https://www.linkedin.com/in/yourname.</p>}
    <p className="mt-2 text-base sm:text-lg text-muted" id="profile-help">Use your profile or one you have permission to review. Apify retrieves public content. OpenAI reviews the available profile details, photos and up to three original posts.</p>
  </form>;
}

export default function Dashboard({user,items,actions}) {
  const [manage,setManage]=useState(false);
  const name=user.name?.trim().split(/\s+/)[0];
  return <main className="mb-14">
    <section className="grid grid-cols-[1fr_28%] md:grid-cols-[1fr_25%] items-center gap-x-3 sm:gap-x-6 py-8 sm:py-12 border-b border-ink">
      <h1 className="display text-[clamp(2.7rem,6.3vw,5.8rem)] [overflow-wrap:anywhere] min-w-0 self-end">
        {items.length?"Welcome back":"Welcome"}{name ? <>, <em className="text-blue ml-[.12em]">{name.length<12?<Underline>{name}.</Underline>:name+"."}</em></>:"."}
      </h1>
      <img className="w-full max-w-[21rem] row-start-1 col-start-2 md:row-span-2 justify-self-end" src="/first-read/pencil.webp" alt="" width="840" height="840"/>
      <div className="col-span-2 md:col-span-1 min-w-0 self-start">
        <p className="mt-5 text-xl sm:text-2xl">{items.length?"Which LinkedIn profile would you like to review?":"Get your first profile review and see what to improve."}</p>
        <ProfileForm items={items} actions={actions}/>
      </div>
    </section>
    {actions.status}
    <section aria-labelledby="history">
      <div className="flex items-baseline flex-wrap gap-x-4 gap-y-1 pt-8 pb-4">
        <h2 className="subhead" id="history">Saved reports</h2><span className="text-muted">{items.length} of 3</span>
        {items.length>0 && <button disabled={!!actions.busy} className="link ml-auto min-h-11" aria-pressed={manage} onClick={()=>setManage(!manage)}>{manage?"Done":"Manage"}</button>}
      </div>
      {!items.length ? <div><p>Your first report will appear here.</p><a className="link inline-block mt-3" href={SAMPLE}>View a sample report</a></div> :
        <>
          <div aria-hidden="true" className="hidden sm:grid grid-cols-[2fr_2fr_1fr_1fr] gap-4 font-semibold border-b border-ink pb-2">
            <span>Profile</span><span>Reviewed</span><span>Score</span><span/>
          </div>
          <ul>{items.map(item=><li key={item.id} className="grid grid-cols-[1fr_auto] sm:grid-cols-[2fr_2fr_1fr_1fr] items-center gap-x-4 gap-y-1 border-b border-rule py-4">
            <span className="font-semibold text-xl [overflow-wrap:anywhere]">{profileLabel(item.profile_url)}</span>
            <time dateTime={item.created_at} className="text-muted text-base sm:text-lg max-sm:row-start-2">{dateLabel(item.created_at,true)}</time>
            <span className="font-bold tabular-nums text-xl max-sm:text-right">{scoreText(item.report.overall_score,100)}</span>
            {manage?<button className="text-danger font-semibold underline underline-offset-4 justify-self-end min-h-11" disabled={!!actions.busy} onClick={()=>actions.remove(item)}>Delete<span className="sr-only"> report for {profileLabel(item.profile_url)} from {dateLabel(item.created_at,true)}</span></button>:
              <a className="link justify-self-end py-2" href={reportLink(item.id)}>View report<span className="sr-only"> for {profileLabel(item.profile_url)} from {dateLabel(item.created_at,true)}</span></a>}
          </li>)}</ul>
          {manage && <button className="mt-5 danger" onClick={()=>actions.remove()} disabled={!!actions.busy}>Delete all reports</button>}
        </>}
    </section>
  </main>;
}
