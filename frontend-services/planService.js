// All plan data functions live in this file.
//   Step 2 (admin): create, edit and delete plans
//   Step 3 (client): send the plan for review, and save the client's answer
//                    (Approved, Changes Requested or Rejected)
//
// A "plan" describes the work we will do for one client:
//   { id, clientId, link, status, reviewToken, reviewHistory, createdAt, updatedAt }
//   reviewHistory → [{ action, comment, date }, ...] (oldest first)
//
// The data is saved in the Django backend. Backend code: work-scheduler-backend/plans/views.py

import { pageLink } from "../config";
import { apiGet, apiGetList, apiPost, apiPatch, apiDelete } from "./api";

// ---------- Step 2: basic plan functions ----------

// Get the list of all plans
export async function getPlans() {
  return apiGetList("/plans/");
}

// Get one plan by id (returns undefined if not found)
export async function getPlanById(id) {
  return apiGet(`/plans/${id}/`);
}

// Save a new plan and return it.   planData → { clientId, link }
export async function addPlan(planData) {
  return apiPost("/plans/", planData);
}

// Change a plan's link.   planData → { link }
export async function updatePlan(id, planData) {
  return apiPatch(`/plans/${id}/`, { link: planData.link });
}

// Delete a plan by id
export async function deletePlan(id) {
  await apiDelete(`/plans/${id}/`);
}

// Count how many plans a client has
export async function countPlansByClient(clientId) {
  const plans = await getPlans();
  return plans.filter((plan) => plan.clientId === Number(clientId)).length;
}

// ---------- Step 3: client review ----------

// The full web address the client opens to review a plan
export function getReviewLink(token) {
  return pageLink(`/review/plan/${token}`);
}

// Admin sends the plan to the client.
// The backend makes the review link (only the first time) and returns the updated plan.
export async function sendPlanForReview(id) {
  return apiPost(`/plans/${id}/send-for-review/`);
}

// Find a plan from the code in the client's review link (undefined if the link is wrong)
export async function getPlanByToken(token) {
  return apiGet(`/plans/review/${token}/`);
}

// Save the client's answer.
//   decision → "Approved", "Changes Requested" or "Rejected"
//   comment  → the changes the client wants (empty for Approved / Rejected)
export async function saveClientReview(token, decision, comment = "") {
  return apiPost(`/plans/review/${token}/`, { decision: decision, comment: comment });
}

// The client's most recent comment (the changes they asked for).
// Returns "" if there isn't one.
export function getLatestClientComment(plan) {
  const history = plan.reviewHistory || [];
  const answers = history.filter(
    (item) => item.action === "Changes Requested" || item.action === "Rejected"
  );
  return answers.length > 0 ? answers[answers.length - 1].comment : "";
}

// Used by the Clients page when a client is deleted. Nothing to do here: the backend
// already deletes everything of the client (and their files) in deleteClient().
export async function deletePlansByClient() {}
