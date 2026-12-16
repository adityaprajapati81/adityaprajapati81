// All editor functions live in this file (Step 7, Step 8 and Step 9).
//
// Two kinds of data are kept here:
//
//   1. EDITORS — the people who edit the videos
//        { id, name, phone, createdAt }
//
//   2. EDIT JOBS — one client's raw data sent to one editor
//        { id, teamId, planId, clientId, editorId, token, status, sentAt,
//          completedAt, editedVideo, editedAt, clientToken, sentToClientAt, videoReviews }
//        token       → the private code in the editor's link (/edit/abc123)
//        editedVideo → what the editor sent: { type: "link", link }
//                      or { type: "file", fileId, fileName, fileSize }
//        clientToken → the private code in the client's video link (/video/xyz789)
//
//      status goes through these steps:
//        "Sent to Editor"        → the admin sent the raw data to the editor (Step 7)
//        "Work Completed"        → the editor clicked "Work Completed"        (Step 8)
//        "Edited Video Received" → the editor sent the edited file or link   (Step 8)
//        "Sent to Client"        → the admin sent the edited video to the client (Step 8)
//        "Video Approved"        → the client clicked Approve                  (Step 9)
//        "Video Changes Requested" → the client clicked Changes (with text)   (Step 9)
//        "Video Rejected"        → the client clicked Reject                   (Step 9)
//      After "Video Changes Requested" or "Video Rejected" the job goes back to
//      Step 7: the admin picks an editor again on the Editors page, and the job
//      goes back to "Sent to Editor".
//      "Video Approved" means the work is COMPLETED (shown on the Dashboard).
//
//      videoReviews → every answer of the client: [{ decision, comment, date }, ...]
//
// The data is saved in the Django backend. Backend code: work-scheduler-backend/editing/views.py

import { pageLink } from "../config";
import { apiGet, apiGetList, apiPost, apiDelete } from "./api";

// The full web address the editor opens
export function getEditorLink(token) {
  return pageLink(`/edit/${token}`);
}

// ---------- Editors ----------

// Get all editors, sorted by name
export async function getEditors() {
  return apiGetList("/editors/");
}

export async function getEditorById(id) {
  return apiGet(`/editors/${id}/`);
}

// true if another editor already has this phone number
export async function isEditorPhoneTaken(phone) {
  const editors = await getEditors();
  return editors.some((editor) => editor.phone === phone);
}

// Add a new editor and return it
export async function addEditor(name, phone) {
  return apiPost("/editors/", { name: name, phone: phone });
}

// Delete an editor (the backend refuses if the editor has jobs)
export async function deleteEditor(id) {
  await apiDelete(`/editors/${id}/`);
}

// ---------- Edit jobs ----------

export async function getJobs() {
  return apiGetList("/jobs/");
}

// Find a job from the code in the editor's link (undefined if the link is wrong)
export async function getJobByToken(token) {
  return apiGet(`/jobs/edit/${token}/`);
}

// How many jobs each editor is working on right now, e.g. { 1702: 2, 1703: 0 }
// (completed jobs, approved by the client, are not counted)
export async function countJobsPerEditor() {
  const jobs = await getJobs();
  const counts = {};
  for (const job of jobs) {
    if (job.status === "Video Approved") continue; // skip completed work
    counts[job.editorId] = (counts[job.editorId] || 0) + 1;
  }
  return counts;
}

// true if the editor has any job at all, even completed ones
// (used to stop an editor from being deleted)
export async function editorHasJobs(editorId) {
  const jobs = await getJobs();
  return jobs.some((job) => job.editorId === Number(editorId));
}

// The editor with the fewest jobs (used to pre-select an editor automatically).
// Returns undefined if there are no editors.
export async function getSuggestedEditor() {
  const editors = await getEditors();
  const counts = await countJobsPerEditor();

  let best;
  for (const editor of editors) {
    const count = counts[editor.id] || 0;
    if (!best || count < (counts[best.id] || 0)) best = editor;
  }
  return best;
}

// Send a team's raw data to an editor.
// If this raw data was already sent before (e.g. a re-edit after the client
// asked for changes or rejected the video), the same job is used again:
// it gets the chosen editor and goes back to "Sent to Editor" (the link stays the same).
export async function sendToEditor(team, editorId) {
  return apiPost("/jobs/", { teamId: team.id, editorId: Number(editorId) });
}

// A WhatsApp link that sends the editor the raw data.
//   - raw data is a link   → the message contains that link
//   - raw data is a file   → the message contains the editor's page, where they can download it
//   - reEditNote (optional) → for a re-edit: what the client said about the last version
// The editor's page link is always included.
export function getEditorWhatsAppLink(editor, clientName, rawData, token, reEditNote = "") {
  let message = `Hello ${editor.name}, please edit the shoot video for ${clientName}.\n`;
  if (reEditNote !== "") {
    message += `${reEditNote}\n`;
  }
  if (rawData.type === "link") {
    message += `Raw data: ${rawData.link}\n`;
  } else {
    message += `Raw file: ${rawData.fileName}\n`;
  }
  message += `Job details: ${getEditorLink(token)}`;
  return `https://wa.me/91${editor.phone}?text=${encodeURIComponent(message)}`;
}

// ---------- Step 8: edited video ----------

// The editor clicked "Work Completed"
export async function markWorkCompleted(token) {
  return apiPost(`/jobs/edit/${token}/completed/`);
}

// The editor sent the edited video (a link or a file)
export async function saveEditedVideo(token, editedVideo) {
  return apiPost(`/jobs/edit/${token}/edited-video/`, editedVideo);
}

// The full web address the CLIENT opens to see the edited video
export function getVideoLink(clientToken) {
  return pageLink(`/video/${clientToken}`);
}

// Find a job from the code in the client's video link (undefined if the link is wrong)
export async function getJobByClientToken(clientToken) {
  return apiGet(`/jobs/video/${clientToken}/`);
}

// Admin: send the edited video to the client.
// The backend makes the client's link (only the first time) and returns the updated job.
export async function sendVideoToClient(jobId) {
  return apiPost(`/jobs/${jobId}/send-to-client/`);
}

// A WhatsApp link that sends the client their edited video link
export function getClientVideoWhatsAppLink(client, clientToken) {
  const message =
    `Hello ${client.businessName}, your edited video is ready. ` +
    `You can see it here: ${getVideoLink(clientToken)}`;
  return `https://wa.me/91${client.phone}?text=${encodeURIComponent(message)}`;
}

// ---------- Step 9: client reviews the edited video ----------

// true once the editor has sent the edited video for the current round
// (used by the editor's pages to show "sent" instead of the buttons)
export function isEditedVideoSent(job) {
  return [
    "Edited Video Received",
    "Sent to Client",
    "Video Approved",
    "Video Changes Requested",
    "Video Rejected",
  ].includes(job.status);
}

// Save the client's answer.
//   decision → "Video Approved", "Video Changes Requested" or "Video Rejected"
//   comment  → the changes the client wants (empty for Approve / Reject)
export async function saveVideoReview(clientToken, decision, comment = "") {
  return apiPost(`/jobs/video/${clientToken}/`, { decision: decision, comment: comment });
}

// The client's most recent change request ("" if there isn't one)
export function getLatestVideoChanges(job) {
  const reviews = job.videoReviews || [];
  const changes = reviews.filter((r) => r.decision === "Video Changes Requested");
  return changes.length > 0 ? changes[changes.length - 1].comment : "";
}

// The client's most recent answer on the video (or undefined if there is none)
export function getLatestVideoReview(job) {
  const reviews = job.videoReviews || [];
  return reviews[reviews.length - 1];
}

// true if the client asked for changes or rejected the video,
// so the job must go back to Step 7 (assign an editor again)
export function needsReEdit(job) {
  return job.status === "Video Changes Requested" || job.status === "Video Rejected";
}

// The note for the editor when a job is sent again (re-edit), based on the
// client's last answer. Returns "" for a first-time job.
export function getReEditNote(job) {
  const review = getLatestVideoReview(job);
  if (!review) return "";
  if (review.decision === "Video Changes Requested") {
    return `The client asked for these changes: "${review.comment}"`;
  }
  if (review.decision === "Video Rejected") {
    return "The client rejected the last version. Please make a new edit.";
  }
  return "";
}

// Used by the Clients page when a client is deleted. Nothing to do here: the backend
// already deletes everything of the client (and their files) in deleteClient().
export async function deleteJobsByClient() {}
