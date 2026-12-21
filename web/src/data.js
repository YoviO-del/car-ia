// The browser and API share an origin. A reverse proxy can mount the JSON API at a prefix.
export const API_BASE = "";
export const APP = "/app";
export const SAMPLE = "/app/sample";
export const SIGN_IN = API_BASE + "/auth/login/linkedin";
export const reportLink = id => APP + "/report/" + encodeURIComponent(id);

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export async function request(path, {method="GET", headers={}, signal, body}={}) {
  const response = await fetch(API_BASE + path, {
    credentials:"include", cache:"no-store", signal, method,
    body:body===undefined?undefined:JSON.stringify(body),
    headers:{Accept:"application/json", ...(body===undefined?{}:{"Content-Type":"application/json"}), ...headers}
  });
  if (response.status === 204) return;
  if (response.status === 401) throw new ApiError(401, "Please sign in again.");
  if (!response.headers.get("content-type")?.includes("application/json"))
    throw new ApiError(response.status, "The server did not return a report. Check your connection and try again.");
  const data = await response.json();
  if (!response.ok) {
    const message = typeof data.detail === "string" ? data.detail :
      response.status === 422 ? "Use a public LinkedIn profile link." : "This request could not be completed.";
    throw new ApiError(response.status, message);
  }
  return data;
}

export function normalizeProfile(value) {
  const input = value.trim();
  const match = input.match(/^(?:https?:\/\/)?(?:(?:www|[a-z]{2})\.)?linkedin\.com\/in\/([^/?#]+)\/?(?:[?#].*)?$/i);
  if (!match) return "";
  let slug;
  try { slug = decodeURIComponent(match[1]); } catch { return ""; }
  if (!/^[\p{L}\p{N}_.-]+$/u.test(slug) || /^\.+$/.test(slug)) return "";
  const url = "https://www.linkedin.com/in/" + encodeURIComponent(slug);
  return url.length <= 250 ? url : "";
}

export function profileLabel(value) {
  const url = normalizeProfile(value || "");
  return url ? decodeURIComponent(url.split("/").pop()) : "LinkedIn profile";
}
export const newest = rows => [...rows].sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at));
export function dateLabel(value, withTime=false) {
  const d = new Date(value);
  if (isNaN(d.getTime())) return "Date unavailable";
  return d.toLocaleString("en-US", {
    month:"short",day:"numeric",year:"numeric",
    ...(withTime ? {hour:"numeric",minute:"2-digit"}:{})
  });
}
export const scoreText = (score, outOf=10) =>
  Number.isFinite(score) ? score + "/" + outOf : "Not evaluated";

// Each section has one general coaching prompt, independent of model-generated feedback.
export const topics = [
  ["work_experience","Experience","What got easier for the people using your work?"],
  ["about","About","Which result best demonstrates the skills you want to use next?"],
  ["education","Education","Which degree, academic distinction or project is most relevant to your goals?"],
  ["connections","Connections","Which classmates, mentors or colleagues know your work firsthand?"],
  ["extracurriculars","Activities","What did you lead or build outside class, and who benefited?"],
  ["headshot","Headshot","Is your face easy to recognize at thumbnail size?"],
  ["cover_photo","Cover photo","Would a campus or hometown image suit your profile?"],
  ["posts","Posts","How does the work you shared relate to your next career step?"]
];

// Derive coverage for saved reports that predate the student rubric as well.
export function scoreCoverage(sections) {
  const missing = topics.filter(([key])=>!Number.isFinite(sections[key]?.score));
  return {count:topics.length-missing.length,missing:missing.map(([,label])=>label)};
}

export const sample = {
  created_at:"2026-12-18", name:"Alex Morgan",
  report:{
    overall_score:82,
    rubric_version:2,
    unavailable_sections:["headshot","cover_photo","posts"],
    priority_improvements:[
      "Lead your internship entry with how your app helped students register for workshops.",
      "Open your About section with your software engineering goal and one verified project result.",
      "Link your coding club workshop materials so recruiters can see what you taught."
    ],
    sections:{
      work_experience:{score:7,reasoning:"Your internship lists the tools behind the registration app. Use two or three bullets to describe the feature you built, who used it and what changed. Include a registration count only if you can verify it."},
      about:{score:8,reasoning:"Your campus projects show relevant skills. Use two or three sentences to connect the strongest result to your goal of becoming a software engineer. Check that your resume is easy to find in Featured."},
      education:{score:9,reasoning:"Your university, degree and graduation date are clear. Include your current GPA if verified. If you earned Dean’s List recognition, add it to Honors & Awards."},
      connections:{score:8,reasoning:"You have 410 connections. Build toward 500 by reconnecting with classmates and workshop mentors who know your work."},
      extracurriculars:{score:9,reasoning:"Your coding club entry explains how you mentored new members. Linking the workshop materials would give recruiters a concrete example of your leadership."},
      headshot:{score:null,reasoning:"This review cannot see your headshot. Choose a shoulders-up portrait in professional clothing with neat grooming. Avoid group, fraternity and social-event photos."},
      cover_photo:{score:null,reasoning:"This review cannot see your cover photo. Consider a clear stock image of your campus or home city."},
      posts:{score:null,reasoning:"No post text was available. Consider sharing what you built or learned and how it relates to your career goals."}
    }
  }
};
