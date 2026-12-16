// Talks to the Django backend. Every service file uses these functions.
//
//   apiGet("/clients/")                 → GET    /api/clients/
//   apiPost("/clients/", { ... })        → POST   /api/clients/
//   apiPatch("/clients/5/", { ... })     → PATCH  /api/clients/5/
//   apiDelete("/clients/5/")            → DELETE /api/clients/5/
//   apiUpload("/files/", file)          → upload one file
//
// If the backend answers with an error, the error message is shown to the user
// (with alert) and an Error is thrown, so the page stops what it was doing.
//
// apiGet() returns undefined when something is not found (404), so pages can
// show "Link not valid" just like before.
//
// If the Django backend can't be reached at all (not running, or not set up on the
// live server), the pages still show: apiGetList() gives an empty list, and a
// notice bar at the top says the server can't be reached (components/ServerNotice.jsx).
// Saving something shows a popup, because it can't be saved.

// Where the Django backend is:
//   - while developing (npm run dev): "/api", which vite.config.js passes on to Django
//   - on the live site (npm run build): the address in the file .env.production,
//     e.g. https://api.kraftcone.in/api
const API_URL = import.meta.env.VITE_API_URL || "/api";

// Thrown when the backend answers with an error.
// error.status is the HTTP status code, e.g. 409.
export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// The name of the event sent when the backend can't be reached.
// components/ServerNotice.jsx listens for it and shows the notice bar.
export const SERVER_UNAVAILABLE_EVENT = "ws:server-unavailable";

let serverDown = false;

// true once a request found that the backend can't be reached
export function isServerDown() {
  return serverDown;
}

// Helper: tell the app the backend can't be reached, and stop the current action
function serverUnavailable(method) {
  serverDown = true;
  window.dispatchEvent(new Event(SERVER_UNAVAILABLE_EVENT));
  if (method !== "GET") {
    // The user tried to save something: tell them it didn't work
    alert("This can't be saved right now: the Work Scheduler server can't be reached. Please try again later.");
  }
  throw new ApiError("The Work Scheduler server can't be reached.", 0);
}

// Helper: send a request and return the JSON answer
async function request(method, path, body, options = {}) {
  const settings = { method: method, headers: {} };

  if (body instanceof FormData) {
    settings.body = body; // a file upload: the browser sets the headers itself
  } else if (body !== undefined) {
    settings.headers["Content-Type"] = "application/json";
    settings.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(API_URL + path, settings);
  } catch {
    // No answer at all: no internet, or the server is down
    serverUnavailable(method);
  }

  // Django always answers with JSON. Anything else (for example the website's own
  // page, which the live server sends for unknown addresses) means the request
  // never reached Django.
  const isJson = (response.headers.get("Content-Type") || "").includes("application/json");
  if (!isJson) serverUnavailable(method);

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const message = data.error || `Something went wrong (error ${response.status})`;
    // options.quiet: the caller handles this error itself, so don't show an alert
    if (!options.quiet) alert(message);
    throw new ApiError(message, response.status);
  }

  return data;
}

// GET. Returns undefined if the backend says "not found" (404).
export async function apiGet(path) {
  try {
    return await request("GET", path, undefined, { quiet: true });
  } catch (error) {
    if (error.status === 404) return undefined;
    if (error.status !== 0) alert(error.message); // 0 = server can't be reached (no popup)
    throw error;
  }
}

// GET a list (e.g. all clients). Returns an empty list if the server can't be
// reached, so the page still shows (empty) instead of breaking.
export async function apiGetList(path) {
  try {
    return await apiGet(path);
  } catch (error) {
    if (error.status === 0) return [];
    throw error;
  }
}

export function apiPost(path, body = {}, options = {}) {
  return request("POST", path, body, options);
}

export function apiPatch(path, body) {
  return request("PATCH", path, body);
}

export function apiDelete(path) {
  return request("DELETE", path);
}

// Upload one file. The backend saves it and returns { fileId, fileName, fileSize }.
export function apiUpload(path, file) {
  const formData = new FormData();
  formData.append("file", file);
  return request("POST", path, formData);
}

// The full address of an API path, e.g. for a download link
export function apiUrl(path) {
  return API_URL + path;
}
