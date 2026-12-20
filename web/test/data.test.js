import test from "node:test";
import assert from "node:assert/strict";
import {normalizeProfile, scoreText, sample, topics, newest, request} from "../src/data.js";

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
