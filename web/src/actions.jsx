import {useRef,useState} from "react";
import {APP, request, reportLink, dateLabel, profileLabel} from "./data.js";
import {Dialog, Feedback, Skeleton} from "./Shared.jsx";

// Only confirm the specific report shown, and never retry a paid operation automatically.
export function useActions(reload) {
  const [confirm,setConfirm]=useState(null);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState(null);
  const pending=useRef(false);
  async function run(label,path,method,headers,body) {
    if(pending.current) return;
    pending.current=true;
    setConfirm(null);
    setBusy(label);
    setError(null);
    try {
      const result=await request(path,{method,headers,body});
      if(method==="DELETE") {
        if(location.pathname===APP) {
          pending.current=false;
          setBusy("");
          reload();
        } else location.replace(APP);
      } else if(path==="/auth/logout") location.replace(APP);
      else location.assign(reportLink(result.id));
    } catch(e) {
      if(e.status===401) {location.replace(APP+"?error=expired"); return;}
      setError(e);
      setBusy("");
      pending.current=false;
    }
  }
  const describe=item=>profileLabel(item.profile_url)+" from "+dateLabel(item.created_at,true);
  function analyze(url,items,saveAsMine=false) {
    const oldest=items.length>=3 ? items.at(-1) : null;
    const start=()=>run("Analyzing profile… This can take a few minutes.", "/analyze","POST",{"Expected-Replacement":oldest?.id??"none"},{linkedinUser:url,save_as_mine:saveAsMine});
    if (!oldest) return start();
    setConfirm({title:"Replace the oldest report?",action:"Replace and analyze",
      text:"All three spaces are full. When the new review succeeds it will replace "+describe(oldest)+". This cannot be undone.",accept:start});
  }
  function forgetLink() {
    setConfirm({title:"Remove your saved link?",action:"Remove link",
      text:"Your reports will stay in your account. You can choose a profile again at any time.",
      accept:()=>run("Removing link…","/profile-link","DELETE")});
  }
  function remove(item) {
    setConfirm({title:item?"Delete this report?":"Delete all reports?",danger:true,
      action:item?"Delete report":"Delete all reports",
      text:item?"Remove "+describe(item)+"? This cannot be undone.":"All your saved reports will be permanently removed. Your account will stay signed in.",
      accept:()=>run("Deleting…",item?"/report/"+encodeURIComponent(item.id):"/reports","DELETE")});
  }
  function refresh(item) {
    setConfirm({title:"Reanalyze this profile?",action:"Reanalyze",
      text:"A new analysis will replace "+describe(item)+" in the same space. Apify and OpenAI will process public profile details, photos and up to three original posts.",
      accept:()=>run("Updating report… This can take a few minutes.","/update-report/"+encodeURIComponent(item.id),"PUT")});
  }
  const dialog=confirm && <Dialog {...confirm} close={()=>setConfirm(null)}>{confirm.text}</Dialog>;
  const status=busy ? <Skeleton message={busy}/> : error ? <Feedback
    message={error.status ? error.message : "We lost the connection. Check your saved reports before trying again."}>
    <a className="link inline-block mt-2" href={APP}>Reload my reports</a>
  </Feedback> : null;
  return {analyze,forgetLink,remove,refresh,busy,status,dialog,logout:()=>run("Signing out…","/auth/logout","POST")};
}
