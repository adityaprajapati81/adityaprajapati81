// All client data functions live in this file (Step 1).
//
// The data is saved in the Django backend (PostgreSQL database).
// Backend code: work-scheduler-backend/clients/views.py
//
// A client looks like:
//   { id, businessName, businessType, contactPerson, phone, email, city,
//     address, notes, status, createdAt, updatedAt }

import { apiGet, apiGetList, apiPost, apiPatch, apiDelete } from "./api";

// Get the list of all clients
export async function getClients() {
  return apiGetList("/clients/");
}

// Get one client by id (returns undefined if not found)
export async function getClientById(id) {
  return apiGet(`/clients/${id}/`);
}

// Save a new client and return it (the backend gives it an id and status "Registered")
export async function addClient(clientData) {
  return apiPost("/clients/", clientData);
}

// Update an existing client's details. You can send only some fields,
// e.g. updateClient(5, { status: "Planning" })
export async function updateClient(id, clientData) {
  return apiPatch(`/clients/${id}/`, clientData);
}

// Delete a client by id.
// The backend also deletes everything of this client: plans, booking (the slot
// becomes free), team, editing job and uploaded files.
export async function deleteClient(id) {
  await apiDelete(`/clients/${id}/`);
}

// Check if a business name is already registered (ignores capital letters and spaces).
// When editing, pass the client's own id as ignoreId so it doesn't match itself.
// (The database also refuses a duplicate name, this check just gives a nicer message first.)
export async function isBusinessNameTaken(businessName, ignoreId = null) {
  const clients = await getClients();
  const nameToCheck = businessName.trim().toLowerCase();
  return clients.some(
    (client) =>
      client.id !== Number(ignoreId) &&
      client.businessName.trim().toLowerCase() === nameToCheck
  );
}
