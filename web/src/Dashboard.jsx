import {useRef,useState} from "react";
import {normalizeProfile,previousProfiles,profileLabel,dateLabel,reportLink,scoreText,SAMPLE} from "./data.js";
import {Underline} from "./Shared.jsx";

function ProfileForm({items,actions,personal,myUrl,cancel}) {
  const [value,setValue]=useState(personal ? myUrl : "");
  const [invalid,setInvalid]=useState(false);
  const recent=personal ? previousProfiles(items).filter(url=>url!==myUrl) : [];
  const input=useRef(null);
  function submit(e) {
    e.preventDefault();
    const url=normalizeProfile(value);
    if (!url) {
      setInvalid(true);
      e.currentTarget.elements.profile.focus();
      return;
    }
    setInvalid(false);
    actions.analyze(url,items,personal);
  }
  return <form onSubmit={submit} className="mt-5" noValidate>
    <label htmlFor="profile" className="block font-bold text-xl">{personal?"Your LinkedIn profile URL":"Another LinkedIn profile URL"}</label>
    <p className="text-muted mt-1 mb-3" id="link-help">{personal ?
      "Save your link once to review your profile with one click next time." :
      "Use a profile you have permission to review. Your saved link won’t change."}</p>
    {recent.length>0 && <div className="mb-3 flex flex-wrap gap-x-4 items-baseline text-base">
      <span>Previously reviewed</span>
      {recent.map(url=><button key={url} type="button" disabled={!!actions.busy}
        className="link py-2 [overflow-wrap:anywhere]" onClick={()=>{
          setValue(url);setInvalid(false);input.current.focus();
        }}>{profileLabel(url)}</button>)}
    </div>}
    <div className="flex flex-col sm:flex-row gap-3">
      <div className="flex flex-1 items-center gap-3 border border-ink bg-white px-4 py-3 min-w-0 focus-within:outline-2 focus-within:outline-blue">
        <span aria-hidden="true" className="rounded-[2px] bg-blue text-white font-bold text-xl size-6 leading-6 text-center shrink-0">in</span>
        <input className="min-w-0 w-full outline-none focus-visible:outline-none text-lg sm:text-xl" id="profile" name="profile" type="url"
          ref={input} autoFocus autoComplete="url" autoCapitalize="none" spellCheck="false"
          aria-invalid={invalid} aria-describedby={invalid?"invalid-url":"link-help profile-help"}
          placeholder="linkedin.com/in/yourname" value={value} disabled={!!actions.busy}
          onChange={e=>{setValue(e.target.value);setInvalid(false);}}/>
      </div>
      <button disabled={!!actions.busy} className="primary text-xl min-h-14" type="submit">{personal?"Save and review":"Analyze profile"}</button>
    </div>
    {invalid && <p role="alert" id="invalid-url" className="mt-2 font-semibold text-danger">Use a link like https://www.linkedin.com/in/yourname.</p>}
    <div className="mt-2 flex flex-wrap gap-x-6 items-center">
      <button type="button" disabled={!!actions.busy} onClick={cancel} className="link min-h-11">Cancel</button>
      {personal && myUrl && <button type="button" disabled={!!actions.busy} onClick={actions.forgetLink} className="text-danger font-semibold underline underline-offset-4 min-h-11">Remove saved link</button>}
    </div>
  </form>;
}

function ReviewControls({myUrl,items,actions}) {
  const [mode,setMode]=useState(null);
  const primary=useRef(null);
  const disabled=!!actions.busy;
  function cancel() {
    setMode(null);
    requestAnimationFrame(()=>primary.current?.focus());
  }
  return <div id="new" className="mt-5 sm:mt-7">
    {mode ? <ProfileForm personal={mode==="mine"} myUrl={myUrl} items={items} actions={actions} cancel={cancel}/> : <>
      <div className="flex flex-col sm:flex-row sm:flex-wrap gap-3">
        <button ref={primary} type="button" className="primary text-xl min-h-14" disabled={disabled}
          aria-describedby="profile-help" onClick={()=>myUrl ? actions.analyze(myUrl,items) : setMode("mine")}>
          Review my profile
        </button>
        <button type="button" className="secondary text-xl min-h-14" disabled={disabled}
          onClick={()=>setMode("other")}>Review another profile</button>
      </div>
      {myUrl && <div className="mt-2 flex flex-wrap items-center gap-x-4">
        <span className="font-semibold [overflow-wrap:anywhere]">linkedin.com/in/{profileLabel(myUrl)}</span>
        <button className="link min-h-11" onClick={()=>setMode("mine")} disabled={disabled}>Change link</button>
      </div>}
    </>}
    <p id="profile-help" className="mt-3 text-base sm:text-lg text-muted">Apify retrieves public content. OpenAI reviews the available profile details, photos and up to three original posts.</p>
  </div>;
}

export default function Dashboard({user,items,myUrl,actions}) {
  const [manage,setManage]=useState(false);
  const name=user.name?.trim().split(/\s+/)[0];
  return <main className="mb-14">
    <section className="grid grid-cols-[1fr_28%] md:grid-cols-[1fr_25%] items-center gap-x-3 sm:gap-x-6 py-8 sm:py-12 border-b border-ink">
      <h1 className="display text-[clamp(2.7rem,6.3vw,5.8rem)] [overflow-wrap:anywhere] min-w-0 self-end">
        {items.length?"Welcome back":"Welcome"}{name ? <>, <em className="text-blue ml-[.12em]">{name.length<12?<Underline>{name}.</Underline>:name+"."}</em></>:"."}
      </h1>
      <img className="w-full max-w-[21rem] row-start-1 col-start-2 md:row-span-2 justify-self-end" src="/first-read/pencil.webp" alt="" width="840" height="840"/>
      <div className="col-span-2 md:col-span-1 min-w-0 self-start">
        <ReviewControls myUrl={myUrl} items={items} actions={actions}/>
      </div>
    </section>
    {actions.status}
    <section aria-labelledby="history">
      <div className="flex items-baseline flex-wrap gap-x-4 gap-y-1 pt-8 pb-4">
        <h2 className="subhead" id="history">Saved reports</h2><span className="text-muted">{items.length} of 3</span>
        {items.length>0 && <button disabled={!!actions.busy} className="link ml-auto min-h-11" aria-pressed={manage} onClick={()=>setManage(!manage)}>{manage?"Done":"Manage"}</button>}
      </div>
      {!items.length ? <p>Your first report will appear here.</p> :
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
      <a className="link inline-block mt-3 py-2" href={SAMPLE}>View a sample report</a>
    </section>
  </main>;
}
