<?php
// WHO is asking, and WHAT they may see and change.
//
// Every request is one of these:
//   admin    → the business owner: sees and changes everything of their business
//   shooter  → a logged-in shooter: only the shoots (teams) they're assigned to
//   editor   → a logged-in editor: only the editing jobs assigned to them
//   social   → a logged-in social media person: only the videos assigned to them to post
//   client   → a logged-in client: only their own plans, booking and videos
//   link     → someone who opened a private link (client, shooter or editor link),
//              not logged in: only what that one link is about
//
// The server checks this on EVERY request, so a person can never get other people's
// work, even by changing the website's code in their browser.

const COLLECTIONS = ['clients', 'plans', 'bookings', 'teams', 'editJobs', 'notifications'];

// The private link types: the link "kind", which list it's in, and which code column
const LINK_KINDS = [
    'plan' => ['plans', 'tok_a'],       // client: plan review   /review/plan/<code>
    'booking' => ['bookings', 'tok_a'], // client: shoot booking /book/<code>
    'shoot' => ['teams', 'tok_a'],      // shooter link          /shoot/<code>
    'edit' => ['editJobs', 'tok_a'],    // editor link           /edit/<code>
    'video' => ['editJobs', 'tok_b'],   // client: video review  /video/<code>
];

// What each kind of person may CHANGE (list → fields). The admin may change everything.
const WRITABLE = [
    'shooter' => ['teams' => ['status', 'completedAt', 'rawData', 'rawDataAt', 'rawDataChangedAt'], 'clients' => ['status', 'updatedAt']],
    'editor' => ['editJobs' => ['status', 'completedAt', 'editedVideo', 'editedAt', 'rawReceivedAt'], 'clients' => ['status', 'updatedAt']],
    'social' => ['editJobs' => ['status', 'socialPosts', 'postedAt'], 'clients' => ['status', 'updatedAt']],
    'plan' => ['plans' => ['status', 'reviewHistory', 'updatedAt'], 'clients' => ['status', 'updatedAt']],
    'booking' => ['bookings' => ['status', 'date', 'slotId', 'bookedAt'], 'clients' => ['status', 'updatedAt']],
    'video' => ['editJobs' => ['status', 'videoReviews'], 'clients' => ['status', 'updatedAt']],
];

// ---------- Reading the stored records ----------

function record_out(array $row): array
{
    $data = json_decode($row['data'], true) ?: [];
    $data['id'] = (int) $row['id'];
    return $data;
}

// Every record of one list of one business (read once per request)
function all_records(int $accountId, string $collection): array
{
    static $cache = [];
    $key = "$accountId:$collection";
    if (!isset($cache[$key])) {
        $q = db()->prepare('SELECT id, data FROM records WHERE account_id = ? AND collection = ? ORDER BY id');
        $q->execute([$accountId, $collection]);
        $cache[$key] = array_map('record_out', $q->fetchAll());
    }
    return $cache[$key];
}

// ---------- Who is asking ----------

// The private link sent by the website (X-Link header "kind:code", or ?link= for downloads)
function link_header(): string
{
    return trim($_SERVER['HTTP_X_LINK'] ?? ($_GET['link'] ?? ''));
}

function find_link_record(string $kind, string $code): ?array
{
    if (!isset(LINK_KINDS[$kind]) || $code === '' || strlen($code) > 80) return null;
    [$collection, $column] = LINK_KINDS[$kind];
    $q = db()->prepare("SELECT * FROM records WHERE collection = ? AND $column = ? LIMIT 1");
    $q->execute([$collection, $code]);
    $row = $q->fetch();
    return $row ?: null;
}

function context(): array
{
    static $ctx = null;
    if ($ctx !== null) return $ctx;

    $link = link_header();
    if ($link !== '') {
        [$kind, $code] = array_pad(explode(':', $link, 2), 2, '');
        $row = find_link_record($kind, $code);
        if (!$row) send_error('This link is not valid', 404);
        if ($kind === 'plan') require_plan_viewer($row);
        if ($kind === 'shoot') require_shoot_viewer($row);
        if ($kind === 'edit') require_edit_viewer($row);
        return $ctx = ['type' => 'link', 'kind' => $kind, 'account_id' => (int) $row['account_id'], 'base' => record_out($row)];
    }

    $user = require_user();
    return $ctx = ['type' => $user['role'], 'account_id' => (int) $user['account_id'], 'user_id' => (int) $user['id'],
                   'client_id' => (int) ($user['client_id'] ?? 0)];
}

// A PLAN can only be opened by a logged-in person: its own client, or the business's admin.
// (Clients create their account right from the plan link: see signup in auth.php.)
function require_plan_viewer(array $row): void
{
    $user = current_user();
    if (!$user) send_error('Please create your account or log in to review your plan.', 401);
    $plan = record_out($row);
    $sameBusiness = (int) $user['account_id'] === (int) $row['account_id'];
    $isItsClient = $user['role'] === 'client' && (int) $user['client_id'] === (int) ($plan['clientId'] ?? 0);
    if (!$sameBusiness || ($user['role'] !== 'admin' && !$isItsClient)) {
        send_error('This plan can only be opened by its client or the business owner.', 403);
    }
}

// A SHOOT can only be opened by a logged-in person: one of its shooters, or the business's
// admin. (No direct access without logging in.)
function require_shoot_viewer(array $row): void
{
    $user = current_user();
    if (!$user) send_error('Please log in to open your shoot.', 401);
    $team = record_out($row);
    $sameBusiness = (int) $user['account_id'] === (int) $row['account_id'];
    $isItsShooter = $user['role'] === 'shooter'
        && in_array((int) $user['id'], array_map('intval', (array) ($team['shooterIds'] ?? [])), true);
    if (!$sameBusiness || ($user['role'] !== 'admin' && !$isItsShooter)) {
        send_error('This shoot can only be opened by its shooter or the business owner.', 403);
    }
}

// An EDITING JOB (editor link /edit/<code>) can only be opened by a logged-in person:
// the editor it was sent to, or the business's admin. (No direct access without logging in,
// the same as the shooter's link.)
function require_edit_viewer(array $row): void
{
    $user = current_user();
    if (!$user) send_error('Please log in to open your editing work.', 401);
    $job = record_out($row);
    $sameBusiness = (int) $user['account_id'] === (int) $row['account_id'];
    $isItsEditor = $user['role'] === 'editor' && (int) $user['id'] === (int) ($job['editorId'] ?? 0);
    if (!$sameBusiness || ($user['role'] !== 'admin' && !$isItsEditor)) {
        send_error('This editing work can only be opened by its editor or the business owner.', 403);
    }
}

// The kind of person for the WRITABLE rules: shooter, editor, social, plan, booking, video
function writer_kind(array $ctx): string
{
    if ($ctx['type'] !== 'link') return $ctx['type'];
    return ['shoot' => 'shooter', 'edit' => 'editor'][$ctx['kind']] ?? $ctx['kind'];
}

// ---------- What they may see ----------
//
// Returns, for each list, which records are visible:
//   'all'          → everything (admin)
//   [id => fields] → only these records; fields = null (whole record) or a list of fields

function visible(): array
{
    static $result = null;
    if ($result !== null) return $result;

    $ctx = context();
    if ($ctx['type'] === 'admin') {
        return $result = array_fill_keys(COLLECTIONS, 'all');
    }

    $acc = $ctx['account_id'];
    $v = array_fill_keys(COLLECTIONS, []);
    $ids = fn(array $records) => array_map(fn($r) => $r['id'], $records);

    // 1. The starting records of this person or link
    $teams = $jobs = $plans = $bookings = [];
    $kind = $ctx['type'] === 'link' ? $ctx['kind'] : $ctx['type'];
    switch ($kind) {
        case 'shooter':
            $teams = array_filter(all_records($acc, 'teams'), fn($t) => in_array((int) $ctx['user_id'], array_map('intval', (array) ($t['shooterIds'] ?? [])), true));
            break;
        case 'editor':
            $jobs = array_filter(all_records($acc, 'editJobs'), fn($j) => (int) ($j['editorId'] ?? 0) === (int) $ctx['user_id']);
            break;
        case 'social':
            $jobs = array_filter(all_records($acc, 'editJobs'), fn($j) => (int) ($j['socialUserId'] ?? 0) === (int) $ctx['user_id']);
            break;
        case 'client':
            // Their own plans and the edited videos sent to them. (To review or book, they open
            // the same private pages as by link.)
            // (only plans already sent to them: drafts stay hidden)
            $plans = array_filter(all_records($acc, 'plans'), fn($p) => (int) ($p['clientId'] ?? 0) === $ctx['client_id']
                                                                        && ($p['reviewToken'] ?? '') !== '');
            foreach (all_records($acc, 'editJobs') as $j) {
                if ((int) ($j['clientId'] ?? 0) === $ctx['client_id'] && ($j['clientToken'] ?? '') !== '') {
                    $v['editJobs'][$j['id']] = ['id', 'clientId', 'planId', 'status', 'clientToken', 'sentToClientAt', 'videoReviews'];
                }
            }
            foreach (all_records($acc, 'clients') as $c) if ($c['id'] === $ctx['client_id']) $v['clients'][$c['id']] = null;
            break;
        case 'shoot': $teams = [$ctx['base']]; break;
        case 'edit':
        case 'video': $jobs = [$ctx['base']]; break;
        case 'plan': $plans = [$ctx['base']]; break;
        case 'booking': $bookings = [$ctx['base']]; break;
    }

    foreach ($teams as $t) $v['teams'][$t['id']] = null;
    foreach ($jobs as $j) $v['editJobs'][$j['id']] = null;

    // 2. What belongs to them (to show the client's name, the shoot date, the raw data, ...)
    $planIds = array_merge(array_column($teams, 'planId'), array_column($jobs, 'planId'), $ids($plans), array_column($bookings, 'planId'));
    $clientIds = array_merge(array_column($teams, 'clientId'), array_column($jobs, 'clientId'), array_column($plans, 'clientId'), array_column($bookings, 'clientId'));
    $teamIds = array_merge($ids($teams), array_column($jobs, 'teamId'));

    foreach (all_records($acc, 'clients') as $c) if (in_array($c['id'], $clientIds, true)) $v['clients'][$c['id']] = null;
    foreach (all_records($acc, 'plans') as $p) if (in_array($p['id'], $planIds, true)) $v['plans'][$p['id']] = null;
    foreach (all_records($acc, 'bookings') as $b) if (in_array($b['planId'] ?? null, $planIds, true)) $v['bookings'][$b['id']] = null;

    // The raw data of an editor's job (the editor needs it); others see only basic team details
    foreach (all_records($acc, 'teams') as $t) {
        if (in_array($t['id'], $teamIds, true) && !array_key_exists($t['id'], $v['teams'])) {
            $v['teams'][$t['id']] = in_array($kind, ['editor', 'edit'], true) ? null : ['id', 'planId', 'clientId', 'status'];
        }
    }
    // A shooter only needs to know if their shoot's video was approved (to lock changes)
    foreach (all_records($acc, 'editJobs') as $j) {
        if (in_array($j['teamId'] ?? null, $ids($teams), true) && !array_key_exists($j['id'], $v['editJobs'])) {
            $v['editJobs'][$j['id']] = ['id', 'teamId', 'planId', 'clientId', 'status'];
        }
    }
    // A shooter sees only what their dashboard needs: the plan link and the shoot date/time.
    // (Not the client's booking link or their review comments.)
    if ($kind === 'shooter') {
        foreach ($v['plans'] as $id => $rule) $v['plans'][$id] = ['id', 'clientId', 'link', 'status', 'createdAt'];
        foreach ($v['bookings'] as $id => $rule) $v['bookings'][$id] = ['id', 'planId', 'clientId', 'date', 'slotId', 'status'];
    }
    // A client booking a slot must see which slots are taken (only date and slot, nothing else)
    if ($kind === 'booking') {
        foreach (all_records($acc, 'bookings') as $b) {
            if (!array_key_exists($b['id'], $v['bookings'])) $v['bookings'][$b['id']] = ['id', 'date', 'slotId', 'status'];
        }
    }
    // Notifications are only for the admin
    $v['notifications'] = [];

    return $result = $v;
}

// The visible records of one list (with fields hidden where needed)
function visible_records(string $collection): array
{
    $ctx = context();
    $rule = visible()[$collection];
    $records = all_records($ctx['account_id'], $collection);
    if ($rule === 'all') return array_values($records);

    $out = [];
    foreach ($records as $r) {
        if (!array_key_exists($r['id'], $rule)) continue;
        $fields = $rule[$r['id']];
        $out[] = $fields === null ? $r : array_intersect_key($r, array_flip($fields));
    }
    return $out;
}

// true if this person may change these fields of this record
function may_change(string $collection, int $id, array $fields): bool
{
    $ctx = context();
    if ($ctx['type'] === 'admin') return true;
    $rule = visible()[$collection];
    if (!is_array($rule) || !array_key_exists($id, $rule) || $rule[$id] !== null) return false; // only fully visible records
    $allowed = WRITABLE[writer_kind($ctx)][$collection] ?? [];
    return count(array_diff($fields, $allowed)) === 0;
}
