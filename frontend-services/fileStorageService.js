// Uploads FILES (raw shoot videos and edited videos) to the Django backend.
//
//   saveFile(file)              → uploads the file, returns its id
//   downloadFile(id, fileName)  → downloads the file again (works on any computer)
//
// The backend saves the file in the work-scheduler-backend/media/ folder.
// Backend code: work-scheduler-backend/uploads/views.py

import { apiUpload, apiUrl } from "./api";

// Upload a file and return its id (keep the id to get the file back later)
export async function saveFile(file) {
  const uploaded = await apiUpload("/files/", file);
  return uploaded.fileId;
}

// Download a saved file to the computer, with its original name
export function downloadFile(id, fileName) {
  // Make a temporary link to the file, click it, then remove it
  const link = document.createElement("a");
  link.href = apiUrl(`/files/${id}/download/`);
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
}

// Turn a size in bytes into readable text, e.g. 15728640 → "15.0 MB"
export function formatFileSize(bytes) {
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(0) + " KB";
  if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  return (bytes / (1024 * 1024 * 1024)).toFixed(2) + " GB";
}
