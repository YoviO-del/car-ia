// The browser and API share an origin. A reverse proxy can mount the JSON API at a prefix.
export const API_BASE = "";
export const APP = "/app";
export const SAMPLE = "/app/sample";
export const SIGN_IN = API_BASE + "/auth/login/linkedin";
export const reportLink = id => APP + "/report/" + encodeURIComponent(id);

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export async function request(path, {method="GET", headers={}, signal}={}) {
  const response = await fetch(API_BASE + path, {
    credentials:"include", cache:"no-store", signal, method,
    headers:{Accept:"application/json", ...headers}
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
  ["about","About","What would you like a reader to remember about you?"],
  ["education","Education","Which course or project connects most closely to your goals?"],
  ["connections","Connections","Who has seen your work and could describe it firsthand?"],
  ["extracurriculars","Activities","What did you take ownership of outside class?"],
  ["headshot","Headshot","Is your face easy to recognize at thumbnail size?"],
  ["cover_photo","Cover photo","What could your banner show about the work you do?"],
  ["posts","Posts","What did you learn on your last project that others could use?"]
];
export const sample = {
  created_at:"2026-12-18", name:"Alex Morgan",
  report:{
    overall_score:82,
    priority_improvements:[
      "Name who used your app and what it helped them do.",
      "Open your About section with the role you want.",
      "Link to a project that shows your work."
    ],
    sections:{
      work_experience:{score:7,reasoning:"Your internship entry lists the tools you used. It leaves out the problem you solved and who benefited."},
      about:{score:8,reasoning:"Your campus projects give a clear picture of what you build. Move your interest in software engineering to the opening sentence."},
      education:{score:9,reasoning:"Your program and graduation date are easy to find. Add one relevant example from your databases course."},
      connections:{score:8,reasoning:"You have a growing network. Stay in touch with teammates and mentors who know your work."},
      extracurriculars:{score:9,reasoning:"Your coding club entry explains how you mentored new members. Include a link to the workshop you created."},
      headshot:{score:null,reasoning:"The report only reviews text. It cannot assess your profile photo."},
      cover_photo:{score:null,reasoning:"The report only reviews text. It cannot assess your banner image."},
      posts:{score:null,reasoning:"This sample profile did not include any posts to review."}
    }
  }
};
