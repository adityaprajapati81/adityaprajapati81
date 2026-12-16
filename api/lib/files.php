<?php
// Uploaded files (raw and edited videos).
//   POST   /api/files       → upload one file (form field "file") → { fileId, fileName, fileSize }
//   GET    /api/files/{id}  → download it (only for people who may see the work it belongs to)
//   DELETE /api/files/{id}  → delete it (the admin; others only a file that's no longer used)
//
// The files are saved in api/uploads/, which visitors can't open directly.

function uploads_dir(): string
{
    return __DIR__ . '/../uploads';
}

// The file ids used in the raw data and edited videos of these records
function file_ids_in(array $records): array
{
    $ids = [];
    foreach ($records as $r) {
        foreach (['rawData', 'editedVideo'] as $key) {
            if (isset($r[$key]['fileId'])) $ids[] = (int) $r[$key]['fileId'];
        }
    }
    return $ids;
}

function file_upload(): void
{
    $ctx = context();
    $allowed = $ctx['type'] === 'link' ? in_array($ctx['kind'], ['shoot', 'edit'], true) : in_array($ctx['type'], ['admin', 'shooter', 'editor'], true);
    if (!$allowed) send_error('Not allowed', 403);

    $file = $_FILES['file'] ?? null;
    if (!$file || $file['error'] === UPLOAD_ERR_NO_FILE) send_error('Choose a file to upload');
    if (in_array($file['error'], [UPLOAD_ERR_INI_SIZE, UPLOAD_ERR_FORM_SIZE], true)) {
        send_error('This file is too big for the server. Send a link (e.g. Google Drive) instead, or ask the admin to raise the upload limit.', 413);
    }
    if ($file['error'] !== UPLOAD_ERR_OK) send_error('The upload failed. Please try again.');
    $maxBytes = (int) (settings()['max_upload_mb'] ?? 500) * 1024 * 1024;
    if ($file['size'] > $maxBytes) send_error('This file is too big. Send a link (e.g. Google Drive) instead.', 413);

    $stored = bin2hex(random_bytes(16)); // a random name on the server, without the original extension
    if (!is_dir(uploads_dir())) mkdir(uploads_dir(), 0755, true);
    if (!move_uploaded_file($file['tmp_name'], uploads_dir() . '/' . $stored)) send_error('The file could not be saved on the server.', 500);

    $name = mb_substr(basename($file['name']), 0, 255);
    db()->prepare('INSERT INTO files (account_id, stored_name, original_name, size, created_at) VALUES (?, ?, ?, ?, ?)')
        ->execute([$ctx['account_id'], $stored, $name, $file['size'], now()]);
    send(['fileId' => (int) db()->lastInsertId(), 'fileName' => $name, 'fileSize' => (int) $file['size']], 201);
}

function find_file(int $id): array
{
    $ctx = context();
    $q = db()->prepare('SELECT * FROM files WHERE id = ? AND account_id = ?');
    $q->execute([$id, $ctx['account_id']]);
    $f = $q->fetch();
    if (!$f) send_error('This file could not be found', 404);
    return $f;
}

function file_download(int $id): void
{
    $ctx = context();
    $f = find_file($id);
    if ($ctx['type'] !== 'admin') {
        $seen = array_merge(file_ids_in(visible_records('teams')), file_ids_in(visible_records('editJobs')));
        if (!in_array($id, $seen, true)) send_error('Not allowed', 403);
    }
    $path = uploads_dir() . '/' . $f['stored_name'];
    if (!is_file($path)) send_error('This file could not be found', 404);

    header('Content-Type: application/octet-stream');
    header('Content-Length: ' . filesize($path));
    header("Content-Disposition: attachment; filename*=UTF-8''" . rawurlencode($f['original_name']));
    header('Cache-Control: private, no-store');
    readfile($path);
    exit;
}

function file_delete(int $id): void
{
    $ctx = context();
    $f = find_file($id);
    if ($ctx['type'] !== 'admin') {
        // Others may only delete a file that no work uses anymore (e.g. the one they just replaced)
        $used = array_merge(file_ids_in(all_records($ctx['account_id'], 'teams')), file_ids_in(all_records($ctx['account_id'], 'editJobs')));
        if (in_array($id, $used, true)) send_error('Not allowed', 403);
    }
    @unlink(uploads_dir() . '/' . $f['stored_name']);
    db()->prepare('DELETE FROM files WHERE id = ?')->execute([$id]);
    send(['ok' => true]);
}
