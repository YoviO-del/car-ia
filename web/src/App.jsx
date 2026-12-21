import {createRoot} from "react-dom/client";
import {useEffect,useState} from "react";
import {APP, SAMPLE, sample, request, newest} from "./data.js";
import {Header, Dialog, Feedback, Skeleton, SignIn, Underline} from "./Shared.jsx";
import Dashboard from "./Dashboard.jsx";
import Report from "./Report.jsx";
import {useActions} from "./actions.jsx";

function Landing({message, preview=false}) {
  const [help,setHelp]=useState(false);
  return <>
    <Header landing onHelp={()=>setHelp(true)}/>
    {message && <Feedback message={message}/>}
    <main className="grid md:grid-cols-[49%_51%] items-center flex-1 py-7 sm:py-9 gap-y-6">
      <div className="relative z-10">
        <p className="label mb-5 lg:mb-8">LinkedIn profile review</p>
        <h1 className="display text-[clamp(3.3rem,14.5vw,6rem)] md:text-[min(7.55vw,7rem)]">
          Give your<br/>work a better<br/><em className="text-blue"><Underline>first read.</Underline></em>
        </h1>
        <p className="mt-6 sm:mt-9 max-w-[34ch] text-xl leading-[1.26] lg:text-[1.65rem]">See what stands out on your LinkedIn profile and what to improve first.</p>
        <div className="mt-6 sm:mt-8">{preview
          ? <a href={SAMPLE} className="primary w-full min-h-15 sm:w-fit px-7 text-xl sm:text-2xl">Explore a sample report</a>
          : <SignIn large/>}</div>
        <p className="mt-2 text-base sm:text-lg text-muted">{preview?"Try a fictional student profile. No sign-in needed.":"We’ll never post to your account."}</p>
      </div>
      <img className="mx-auto w-full max-w-[28rem] md:max-w-none md:w-[105%] md:-ml-[5%] max-h-[78vh] object-contain" width="1254" height="1254" src="/first-read/student.webp" alt="A student’s draft says “Built an app.” A note asks, “What changed?”"/>
    </main>
    <footer className="border-t border-ink flex justify-between gap-4 py-4 text-base">
      <button className="hover:underline" onClick={()=>setHelp(true)}>How it works</button>
      <a className="link" href={SAMPLE}>View sample report</a>
    </footer>
    {help && <Dialog title="How it works" close={()=>setHelp(false)}>
      {preview ? <ol className="list-decimal pl-5 space-y-3">
        <li>Open the sample to see a fictional student’s profile review.</li>
        <li>Read the numbered edits in order of priority. Start with the first one.</li>
        <li>Choose a section to read the reasoning behind its score. Missing information is marked “Not evaluated”.</li>
      </ol> : <ol className="list-decimal pl-5 space-y-3">
        <li>Sign in to save your reports. Paste your LinkedIn profile link or one you have permission to review.</li>
        <li>Apify retrieves public profile details and up to three original posts. OpenAI reviews the available text, headshot and cover photo. Signing in does not unlock private content.</li>
        <li>Start with the numbered edits, then open each section for details. Only scored sections count toward the overall score.</li>
      </ol>}
      <a className="link inline-block mt-5" href={SAMPLE}>Explore the sample report</a>
    </Dialog>}
  </>;
}

const path=location.pathname;
const id=path.startsWith(APP+"/report/") ? path.split("/").pop() : null;
const authError=new URLSearchParams(location.search).get("error");
const messages={
  setup:"LinkedIn sign-in isn’t configured. You can still open the sample report.",
  signin:"Sign-in didn’t finish. Allow cookies and try again in this browser.",
  expired:"Your session ended. Sign in to see your reports."
};

function App() {
  const [view,setView]=useState({loading:true});
  const [version,setVersion]=useState(0);
  const retry=()=>setVersion(v=>v+1);
  const actions=useActions(retry);
  useEffect(()=>{
    const controller=new AbortController();
    const signal=controller.signal;
    async function load() {
      setView({loading:true});
      let account;
      try {
        account=await request("/",{signal});
        if (id && !/^[a-f\d-]{36}$/i.test(id)) throw new Error("Invalid report link.");
        const data=await request(id?"/report/"+id:"/reports",{signal});
        if (!signal.aborted) setView(id ? {account,item:data} : {account,items:newest(data)});
      } catch(error) {
        if (signal.aborted) return;
        if(error.status===401) {
          if(id) location.replace(APP+"?error=expired");
          else setView({signedOut:true});
        } else setView({account,error:error.status===404?"This report was removed or replaced.": "We couldn’t load this page. Check your connection and try again."});
      }
    }
    load();
    return ()=>controller.abort();
  },[version]);

  if (view.signedOut) return <Landing message={Object.hasOwn(messages,authError) ? messages[authError] : ""}/>;
  return <>
    <Header account={view.account} onLogout={actions.logout} busy={actions.busy}/>
    {view.loading ? <Skeleton message={id?"Loading your report…":"Opening First Read…"}/> :
      view.error ? <main><Feedback message={view.error} retry={retry}/>{id && <a className="link" href={APP}>Back to my reports</a>}</main> :
      id ? <Report item={view.item} actions={actions}/> : <Dashboard user={view.account} items={view.items} actions={actions}/>}
    {actions.dialog}
  </>;
}

// The sample loads from a fixture and never requests account details or reports.
const demo=path===SAMPLE;
const preview=document.documentElement.hasAttribute("data-preview");
document.title=(demo?"Sample report":id?"Profile review":"LinkedIn profile review")+" | First Read";
window.addEventListener("pageshow",event=>{if(event.persisted && !demo) location.reload();});
createRoot(document.getElementById("root")).render(<div className="page">
  {demo ? <><Header demo preview={preview}/><Report item={sample} demo/></> : preview ? <Landing preview/> : <App/>}
</div>);
