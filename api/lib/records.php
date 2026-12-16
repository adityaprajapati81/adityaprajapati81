<?php
// The work data: clients, plans, bookings, teams (shoots), editJobs, notifications.
//
//   GET    /api/records/{list}        → the records this person may see
//   POST   /api/records/{list}        → add a record (admin; others: notifications only)
//   PATCH  /api/records/{list}/{id}   → change some fields of a record
//   DELETE /api/records/{list}/{id}   → delete a record (admin only)
//   GET    /api/link/{kind}/{code}    → open a private link (no login needed)

function check_collection(string $collection): void
{
    if (!in_array($collection, COLLECTIONS, true)) send_error('Unknown list', 404);
}

// The private link codes of a record, saved in their own columns so links are found fast
function link_codes(string $collection, array $data): array
{
    $code = fn($key) => isset($data[$key]) && $data[$key] !== '' ? substr((string) $data[$key], 0, 80) : null;
    switch ($collection) {
        case 'plans': return [$code('reviewToken'), null];
        case 'bookings':
        case 'teams': return [$code('token'), null];
        case 'editJobs': return [$code('token'), $code('clientToken')];
    }
    return [null, null];
}

function load_record(int $accountId, string $collection, int $id): array
{
    $q = db()->prepare('SELECT * FROM records WHERE id = ? AND account_id = ? AND collection = ?');
    $q->execute([$id, $accountId, $collection]);
    $row = $q->fetch();
    if (!$row) send_error('Not found', 404);
    return record_out($row);
}

function save_record(string $collection, int $id, array $data): void
{
    unset($data['id']);
    $json = json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    if (strlen($json) > 2000000) send_error('This is too much data for one item', 413);
    [$a, $b] = link_codes($collection, $data);
    db()->prepare('UPDATE records SET data = ?, tok_a = ?, tok_b = ?, updated_at = ? WHERE id = ?')
        ->execute([$json, $a, $b, now(), $id]);
}

// Rules the server checks itself, so they hold even if two people click at once
function check_rules(int $accountId, string $collection, array $record): void
{
    // The same date + time slot can be booked only once
    if ($collection === 'bookings' && ($record['status'] ?? '') === 'Booked') {
        foreach (all_records($accountId, 'bookings') as $b) {
            if ($b['id'] !== ($record['id'] ?? 0) && ($b['status'] ?? '') === 'Booked'
                && ($b['date'] ?? '') === ($record['date'] ?? '') && ($b['slotId'] ?? '') === ($record['slotId'] ?? '')) {
                send_error('This slot was just booked by someone else', 409);
            }
        }
    }
}

function records_list(string $collection): void
{
    check_collection($collection);
    send(visible_records($collection));
}

function records_create(string $collection): void
{
    check_collection($collection);
    $ctx = context();
    if ($ctx['type'] !== 'admin' && $collection !== 'notifications') send_error('Not allowed', 403);

    $data = body();
    unset($data['id']);
    if ($collection === 'notifications') {
        // Anyone working on the business may leave the admin a notification (text + page only)
        $data = ['message' => mb_substr(text_value($data, 'message'), 0, 500), 'link' => mb_substr(text_value($data, 'link'), 0, 200),
                 'read' => false, 'createdAt' => gmdate('c')];
        if ($data['message'] === '') send_error('Empty notification');
    }
    check_rules($ctx['account_id'], $collection, $data);

    $json = json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    if (strlen($json) > 2000000) send_error('This is too much data for one item', 413);
    [$a, $b] = link_codes($collection, $data);
    db()->prepare('INSERT INTO records (account_id, collection, tok_a, tok_b, data, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)')
        ->execute([$ctx['account_id'], $collection, $a, $b, $json, now(), now()]);
    $data['id'] = (int) db()->lastInsertId();
    send($data, 201);
}

function records_update(string $collection, int $id): void
{
    check_collection($collection);
    $ctx = context();
    $changes = body();
    unset($changes['id']);
    if (!may_change($collection, $id, array_keys($changes))) send_error('Not allowed', 403);

    $record = array_merge(load_record($ctx['account_id'], $collection, $id), $changes);
    check_rules($ctx['account_id'], $collection, $record);
    save_record($collection, $id, $record);
    send($record);
}

function records_delete(string $collection, int $id): void
{
    check_collection($collection);
    $ctx = context();
    if ($ctx['type'] !== 'admin') send_error('Only the admin can delete', 403);
    load_record($ctx['account_id'], $collection, $id);
    db()->prepare('DELETE FROM records WHERE id = ?')->execute([$id]);
    send(['ok' => true]);
}

// Open a private link. The website then sends "X-Link: kind:code" with its next requests,
// and gets only what that link is about.
function link_open(string $kind, string $code): void
{
    $row = find_link_record($kind, $code);
    if (!$row) send_error('This link is not valid', 404);
    if ($kind === 'plan') require_plan_viewer($row);
    if ($kind === 'shoot') require_shoot_viewer($row);
    if ($kind === 'edit') require_edit_viewer($row);
    send(record_out($row));
}
