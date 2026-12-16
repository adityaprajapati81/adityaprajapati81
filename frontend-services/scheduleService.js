// All shoot booking functions live in this file (Step 4).
//
// A "booking" connects a client's approved plan to a shoot date and time slot:
//   { id, planId, clientId, token, status, date, slotId, createdAt, bookedAt }
//
//   status "Link Sent" → the admin sent the booking link, the client hasn't picked yet
//   status "Booked"    → the client picked a date + slot (this slot is now taken)
//
// The data is saved in the Django backend. Backend code: work-scheduler-backend/scheduling/views.py
// The database makes sure the same date + slot can never be booked twice.

import { pageLink } from "../config";
import { apiGet, apiGetList, apiPost } from "./api";

// ---------- Time slots ----------
// The slots the client can choose from, every day.
// To change them, edit this list:
//   id        → a unique name (don't change it after bookings exist)
//   label     → the text the client sees
//   startHour → the hour the slot starts, in 24-hour time (used to grey out
//               slots that have already started today)
export const TIME_SLOTS = [
  { id: "slot1", label: "9:00 AM - 11:00 AM", startHour: 9 },
  { id: "slot2", label: "11:00 AM - 1:00 PM", startHour: 11 },
  { id: "slot3", label: "2:00 PM - 4:00 PM", startHour: 14 },
  { id: "slot4", label: "4:00 PM - 6:00 PM", startHour: 16 },
];

// ---------- Small helpers ----------

// Turn a JavaScript Date into "YYYY-MM-DD" (e.g. "2026-12-14")
export function toDateKey(date) {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

// Turn "2026-12-14" into a readable date: "Mon, 14 Dec 2026"
export function formatDate(dateKey) {
  const [year, month, day] = dateKey.split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

// Get the label of a slot from its id, e.g. "slot1" → "9:00 AM - 11:00 AM"
export function getSlotLabel(slotId) {
  const slot = TIME_SLOTS.find((s) => s.id === slotId);
  return slot ? slot.label : "";
}

// The full web address the client opens to book the shoot
export function getBookingLink(token) {
  return pageLink(`/book/${token}`);
}

// ---------- Reading bookings ----------

export async function getBookings() {
  return apiGetList("/bookings/");
}

// The booking for one plan (or undefined if the link hasn't been sent yet)
export async function getBookingByPlan(planId) {
  const bookings = await getBookings();
  return bookings.find((b) => b.planId === Number(planId));
}

// Find a booking from the code in the client's link (undefined if the link is wrong)
export async function getBookingByToken(token) {
  return apiGet(`/bookings/book/${token}/`);
}

// ---------- Is a slot free? ----------

// true if ANY client has already booked this date + slot
export async function isSlotTaken(dateKey, slotId) {
  const bookings = await getBookings();
  return bookings.some(
    (b) => b.status === "Booked" && b.date === dateKey && b.slotId === slotId
  );
}

// true if the slot is in the past (an earlier day, or a slot that already started today)
export function isSlotInPast(dateKey, slot) {
  const now = new Date();
  const todayKey = toDateKey(now);

  if (dateKey < todayKey) return true; // an earlier day
  if (dateKey === todayKey && slot.startHour <= now.getHours()) return true; // already started
  return false;
}

// ---------- Changing bookings ----------

// Admin: create the booking link for a plan (or return the existing one)
export async function createBookingLink(plan) {
  return apiPost("/bookings/", { planId: plan.id });
}

// Client: book a date + slot.
// Returns true if it worked, or false if someone else took the slot first.
export async function bookSlot(token, dateKey, slotId) {
  try {
    // quiet: we show our own message for "slot taken", so no alert here
    await apiPost(`/bookings/book/${token}/`, { date: dateKey, slotId: slotId }, { quiet: true });
    return true;
  } catch (error) {
    if (error.status === 409) return false; // the slot is already taken
    if (error.status !== 0) alert(error.message); // 0 = server can't be reached (no popup)
    throw error;
  }
}

// Admin: cancel a booking. The slot becomes free again and the client can
// use the same link to pick a new date.
export async function cancelBooking(id) {
  return apiPost(`/bookings/${id}/cancel/`);
}

// Used by the Clients page when a client is deleted. Nothing to do here: the backend
// already deletes everything of the client (and their files) in deleteClient().
export async function deleteBookingsByClient() {}
