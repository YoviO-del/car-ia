import {useRef, useEffect, useState} from "react";
import {APP, SAMPLE, SIGN_IN} from "./data.js";

export function Underline({children}) {
  return <span className="relative inline-block">{children}
    <svg aria-hidden="true" viewBox="0 0 252 12" preserveAspectRatio="none" className="absolute -bottom-[.06em] left-0 w-full h-[.11em] overflow-visible fill-blue">
      <path d="M0 8Q102 -5 250 6L246 8Q103 3 4 12ZM4 8Q107 0 252 7Q108 -3 4 8Z"/>
    </svg>
  </span>;
}

export function SignIn({large=false}) {
  const [opening,setOpening]=useState(false);
  useEffect(()=>{
    if (!opening) return;
    const timer=setTimeout(()=>setOpening(false),10000);
    return ()=>clearTimeout(timer);
  },[opening]);
  function start(e) {
    if(e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || e.button!==0) return;
    if(opening) e.preventDefault();
    else setOpening(true);
  }
  return <a href={SIGN_IN} onClick={start} aria-disabled={opening} aria-live="polite" className={large ? "primary w-full gap-3 text-xl sm:text-2xl min-h-15 sm:w-fit px-7":"primary px-3 text-base sm:px-5 sm:text-xl"}>
    {large && <span aria-hidden="true" className="rounded-[2px] bg-white text-blue font-extrabold text-2xl leading-7 size-7">in</span>}
    {opening ? <span>Opening LinkedIn…</span> : <span>Sign in<span className={large?"":"max-sm:sr-only"}> with LinkedIn</span></span>}
  </a>;
}

export function Header({account, demo=false, landing=false, signedOut=false, onHelp, onLogout, busy}) {
  const initials=account?.name?.trim().split(/\s+/).slice(0,2).map(v=>v[0]).join("").toUpperCase();
  return <header className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-ink min-h-18 py-4 sm:min-h-22">
    <div className="flex items-center gap-6">
      <a href={APP} className="flex items-center gap-2 sm:gap-3">
        <img alt="" className="w-9 sm:w-13" src="/first-read/book.svg"/>
        <span className="font-serif text-[clamp(1.7rem,3.05vw,2.8rem)] font-extrabold tracking-[-.058em] leading-none pt-[.18em]">First Read</span>
      </a>
      {demo && <span className="hidden sm:block border-l border-rule pl-6 text-xl font-semibold">Sample report</span>}
    </div>
    {account ?
      <nav aria-label="Account" className="flex items-center gap-3 sm:gap-6 text-base sm:text-lg font-semibold">
        {demo ? <a className="link py-2" href={APP}>My reports</a> : <a className="hidden sm:inline hover:underline" href={APP}>My reports</a>}
        <button disabled={busy} className="hover:underline text-base sm:text-lg min-h-11" onClick={onLogout}>Sign out</button>
        <span className="hidden border border-ink size-10 md:grid place-items-center rounded-full" aria-label={account.name || "Account"}>{initials||"Me"}</span>
      </nav> : demo ? (signedOut ? <SignIn/> : <a className="link" href={APP}>Home</a>) : landing ?
      <nav className="flex items-center gap-7 text-base sm:text-xl font-medium">
        <button type="button" className="hidden sm:inline hover:underline min-h-11" onClick={onHelp}>How it works</button>
        <a href={SAMPLE} className="hover:underline underline-offset-4 py-2">Sample report</a>
      </nav> : null}
  </header>;
}

export function Dialog({title,children,close,accept,action,danger=false}) {
  const ref=useRef(null);
  useEffect(()=>{
    const dialog=ref.current;
    dialog.showModal();
    return ()=>dialog.close();
  },[]);
  return <dialog ref={ref} onCancel={close} aria-labelledby="dialog-title">
    <h2 id="dialog-title" className="subhead">{title}</h2>
    <div className="my-5 [overflow-wrap:anywhere]">{children}</div>
    <div className="flex flex-wrap justify-end gap-3">
      <button type="button" className="secondary" onClick={close}>{accept?"Cancel":"Close"}</button>
      {accept && <button type="button" className={danger?"danger":"primary"} onClick={accept}>{action}</button>}
    </div>
  </dialog>;
}

export function Feedback({message,retry,children}) {
  return <div role="alert" className="my-5 border-y border-danger py-4">
    <p className="text-danger font-semibold">{message}</p>
    {retry && <button className="link mt-2" onClick={retry}>Try again</button>}
    {children}
  </div>;
}

export function Skeleton({message="Loading your review…"}) {
  return <div role="status" className="py-8 sm:py-14">
    <p className="label mb-5">{message}</p>
    <div aria-hidden="true" className="space-y-5">
      <div className="line h-14 w-2/3"/><div className="line h-5 w-1/2"/>
      <div className="border-t border-rule mt-10 pt-8 grid gap-8 md:grid-cols-[1fr_2fr]">
        {[1,2].map(i=><div key={i} className="space-y-5">
          <div className="line h-8 w-3/4"/><div className="line h-5"/><div className="line h-5 w-5/6"/>
        </div>)}
      </div>
    </div>
  </div>;
}
