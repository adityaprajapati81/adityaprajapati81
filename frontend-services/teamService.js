// All shoot team functions live in this file (Step 5).
//
// A "team" is the people sent to do one client's shoot:
//   {
//     id, planId, clientId,
//     members: [ { name, phone }, ... ],   ← the shooters
//     token,                               ← the private code in the shooter's link
//     status,                              ← see below
//     completedAt,                         ← when "Shooting Completed" was clicked
//     rawData: { type, link, fileId, fileName, fileSize },  ← what the shooter sent
//     rawDataAt                            ← when the raw data was sent
//   }
//
//   status "Assigned"          → the team is saved, the shoot hasn't happened yet
//   status "Shoot Completed"   → the shooter clicked "Shooting Completed"
//   status "Raw Data Received" → the shooter sent the file or link
//
// The data is saved in the Django backend. Backend code: work-scheduler-backend/teams/views.py

import { pageLink } from "../config";
import { apiGet, apiGetList, apiPost } from "./api";

// ---------- Reading ----------

export async function getTeams() {
  return apiGetList("/teams/");
}

// The team of one plan (or undefined if no team is assigned yet)
export async function getTeamByPlan(planId) {
  const teams = await getTeams();
  return teams.find((team) => team.planId === Number(planId));
}

// Find a team from the code in the shooter's link (undefined if the link is wrong)
export async function getTeamByToken(token) {
  return apiGet(`/teams/shoot/${token}/`);
}

// The full web address the shooter opens
export function getShooterLink(token) {
  return pageLink(`/shoot/${token}`);
}

// A WhatsApp link that sends one team member their shoot details and link
export function getShooterWhatsAppLink(member, clientName, shootWhen, token) {
  const message =
    `Hello ${member.name}, you are assigned to the shoot for ${clientName} on ${shootWhen}.\n` +
    `Open this link for the details. After the shoot, use it to mark the shoot completed and send the raw data:\n` +
    getShooterLink(token);
  return `https://wa.me/91${member.phone}?text=${encodeURIComponent(message)}`;
}

// ---------- Admin ----------

// Save the team of a plan. Creates the team the first time, or updates
// the members if a team already exists (the link stays the same).
export async function saveTeam(plan, members) {
  return apiPost("/teams/", { planId: plan.id, members: members });
}

// ---------- Shooter ----------

// The shooter clicked "Shooting Completed"
export async function markShootCompleted(token) {
  return apiPost(`/teams/shoot/${token}/completed/`);
}

// The shooter sent the raw data.
//   rawData is either { type: "link", link: "https://..." }
//   or { type: "file", fileId, fileName, fileSize }   (the file is uploaded first, see fileStorageService)
export async function saveRawData(token, rawData) {
  return apiPost(`/teams/shoot/${token}/raw-data/`, rawData);
}

// Used by the Clients page when a client is deleted. Nothing to do here: the backend
// already deletes everything of the client (and their files) in deleteClient().
export async function deleteTeamsByClient() {}
