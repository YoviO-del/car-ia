import test from "node:test";
import assert from "node:assert/strict";
import {normalizeProfile, scoreText, scoreCoverage, sample, topics, newest, request} from "../src/data.js";

test("sample average excludes missing sections and matches the report",()=>{
  const {sections,overall_score,unavailable_sections}=sample.report;
  const valid=Object.values(sections).filter(s=>Number.isFinite(s.score));
  assert.equal(overall_score,Math.round(10*valid.reduce((n,s)=>n+s.score,0)/valid.length));
  assert.deepEqual(unavailable_sections,["headshot","cover_photo","posts"]);
  assert.deepEqual(scoreCoverage(sections),{count:5,missing:["Headshot","Cover photo","Posts"]});
  assert.ok(sample.report.priority_improvements.every(t=>!/^\d+[.)]/.test(t)));
});

test("older reports with a real zero and absent sections remain readable",()=>{
  const summary=scoreCoverage({about:{score:0},posts:{score:null}});
  assert.equal(summary.count,1);
  assert.equal(summary.missing.length,7);
  assert.ok(!summary.missing.includes("About"));
  assert.ok(summary.missing.includes("Posts"));
});

test("profile URLs match the API and omit tracking data",()=>{
  const valid="https://www.linkedin.com/in/student-1";
  for (const s of ["linkedin.com/in/student-1",valid,valid+"/?trk=feed"," https://uk.linkedin.com/in/student-1#info "])
    assert.equal(normalizeProfile(s),valid);
  for(const s of ["","https://linkedin.com.attacker/in/name","www.linkedin.com/in/x/../foo","linkedin.com/in/%2f","linkedin.com/in/..","linkedin.com/company/test","linkedin.com/in/"+"x".repeat(240)])
    assert.equal(normalizeProfile(s),"");
  assert.equal(normalizeProfile("linkedin.com/in/olá"),"https://www.linkedin.com/in/ol%C3%A1");
});

test("missing sections are different from zero",()=>{
  assert.equal(scoreText(0),"0/10");
  assert.equal(scoreText(0,100),"0/100");
  assert.equal(scoreText(null),"Not evaluated");
  assert.equal(scoreText(undefined),"Not evaluated");
  assert.equal(topics.length,8);
  for (const [key] of topics) assert.ok(sample.report.sections[key].reasoning);
});

test("history is newest first without changing the API response",()=>{
  const a={created_at:"2026-11-05T18:41:00Z"}, b={created_at:"2026-11-05T16:01:00-05:00"};
  const list=[a,b];
  assert.deepEqual(newest(list),[b,a]);
  assert.deepEqual(list,[a,b]);
});

test("client sends cookies, handles 204 and surfaces expired sessions",async t=>{
  t.mock.method(globalThis,"fetch",async (url,opts)=>{
    assert.equal(opts.credentials,"include");
    return new Response(null,{status:opts.method==="DELETE"?204:401});
  });
  assert.equal(await request("/reports",{method:"DELETE"}),undefined);
  await assert.rejects(request("/reports"),{status:401});
});

test("profile submissions stay out of the request URL",async t=>{
  const body={linkedinUser:"https://www.linkedin.com/in/example"};
  t.mock.method(globalThis,"fetch",async (url,opts)=>{
    assert.equal(url,"/analyze");
    assert.equal(opts.headers["Content-Type"],"application/json");
    assert.deepEqual(JSON.parse(opts.body),body);
    return Response.json({id:"created"},{status:201});
  });
  assert.deepEqual(await request("/analyze",{method:"POST",body}),{id:"created"});
});
