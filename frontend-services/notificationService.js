// All admin notification functions live in this file.
//
// Every time something happens in a step (client registered, plan sent,
// client approved the plan, ...), the page calls addNotification().
// The admin sees them on the Notifications page, and the sidebar shows
// how many are unread.
//
// They are saved in the Django backend, so a notification added from the
// client's phone reaches the admin. Backend code: work-scheduler-backend/notifications/views.py

import { apiGetList, apiPost } from "./api";

// Get all notifications, newest first
export async function getNotifications() {
  return apiGetList("/notifications/");
}

// Add a new notification.
//   message → the text the admin will read
//   link    → (optional) the page to open when the admin clicks "View", e.g. "/plans"
export async function addNotification(message, link = "") {
  await apiPost("/notifications/", { message: message, link: link });
}

// How many notifications the admin hasn't seen yet
export async function countUnread() {
  const list = await getNotifications();
  return list.filter((n) => !n.read).length;
}

// Mark every notification as read
export async function markAllAsRead() {
  await apiPost("/notifications/read-all/");
}
