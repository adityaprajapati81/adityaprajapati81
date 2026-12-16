<?php
// The TEAM of a business: the people the admin adds, each with their own login.
//   role "shooter" → sees only the shoots they're assigned to
//   role "editor"  → sees only the editing work they're assigned to
//   role "social"  → sees only the videos they're assigned to post on social media
//   role "client"  → a client's own login: sees only their own plan, booking and videos
// People can also add themselves with the business JOIN CODE (see auth.php).

const TEAM_ROLES = ['shooter', 'editor', 'social'];

function team_row(array $u, bool $full): array
{
    $row = ['id' => (int) $u['id'], 'name' => $u['name'], 'role' => $u['role']];
    if ($full) {
        $row['phone'] = $u['phone'];
        $row['email'] = $u['email'];
        $row['createdAt'] = str_replace(' ', 'T', $u['created_at']) . 'Z';
        $row['clientId'] = $u['client_id'] !== null ? (int) $u['client_id'] : null;
    }
    return $row;
}

// GET /api/team → the team of the business.
// The admin sees everything; others only see names and roles.
function team_list(): void
{
    $ctx = context();
    if ($ctx['type'] === 'client') send([]); // clients don't see the team
    $q = db()->prepare('SELECT * FROM users WHERE account_id = ? AND active = 1 ORDER BY name');
    $q->execute([$ctx['account_id']]);
    $full = $ctx['type'] === 'admin';
    $people = $q->fetchAll();
    if (!$full) $people = array_filter($people, fn($u) => $u['role'] !== 'client'); // only the admin sees client logins
    send(array_values(array_map(fn($u) => team_row($u, $full), $people)));
}

// POST /api/team → the admin adds a person { name, phone, email, role, password }
function team_create(): void
{
    $admin = require_admin();
    $d = body();
    $name = text_value($d, 'name');
    $phone = text_value($d, 'phone');
    $email = strtolower(text_value($d, 'email'));
    $role = text_value($d, 'role');
    $password = (string) ($d['password'] ?? '');

    if (mb_strlen($name) < 2) send_error('Enter the name');
    if (!is_valid_phone($phone)) send_error('Enter a 10-digit mobile number');
    if (!is_valid_email($email)) send_error('Enter a valid email');
    if (!in_array($role, TEAM_ROLES, true)) send_error('Choose a role');
    if (!is_strong_password($password)) send_error("The password doesn't follow all the rules");
    if (email_in_use($email)) send_error('Someone already uses this email to log in', 409);

    db()->prepare('INSERT INTO users (account_id, role, name, phone, email, password_hash, active, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, 1, ?)')
        ->execute([$admin['account_id'], $role, $name, $phone, $email, password_hash($password, PASSWORD_DEFAULT), now()]);
    $q = db()->prepare('SELECT * FROM users WHERE id = ?');
    $q->execute([(int) db()->lastInsertId()]);
    send(team_row($q->fetch(), true), 201);
}

function find_team_member(array $admin, int $id): array
{
    $q = db()->prepare('SELECT * FROM users WHERE id = ? AND account_id = ? AND active = 1 AND role <> "admin"');
    $q->execute([$id, $admin['account_id']]);
    $u = $q->fetch();
    if (!$u) send_error('Team member not found', 404);
    return $u;
}

// PATCH /api/team/{id} → the admin changes name, phone or sets a new password
function team_update(int $id): void
{
    $admin = require_admin();
    $u = find_team_member($admin, $id);
    $d = body();

    $name = array_key_exists('name', $d) ? text_value($d, 'name') : $u['name'];
    $phone = array_key_exists('phone', $d) ? text_value($d, 'phone') : $u['phone'];
    if (mb_strlen($name) < 2) send_error('Enter the name');
    if (!is_valid_phone($phone)) send_error('Enter a 10-digit mobile number');
    db()->prepare('UPDATE users SET name = ?, phone = ? WHERE id = ?')->execute([$name, $phone, $id]);

    if (($d['password'] ?? '') !== '') {
        if (!is_strong_password($d['password'])) send_error("The password doesn't follow all the rules");
        db()->prepare('UPDATE users SET password_hash = ? WHERE id = ?')
            ->execute([password_hash($d['password'], PASSWORD_DEFAULT), $id]);
        db()->prepare('DELETE FROM sessions WHERE user_id = ?')->execute([$id]); // log them out everywhere
    }
    $q = db()->prepare('SELECT * FROM users WHERE id = ?');
    $q->execute([$id]);
    send(team_row($q->fetch(), true));
}

// DELETE /api/team/{id} → the admin removes a person: they can't log in anymore.
// (Their name stays on the work they did.)
function team_remove(int $id): void
{
    $admin = require_admin();
    find_team_member($admin, $id);
    db()->prepare('UPDATE users SET active = 0, email = CONCAT("removed-", id, "-", email) WHERE id = ?')->execute([$id]);
    db()->prepare('DELETE FROM sessions WHERE user_id = ?')->execute([$id]);
    send(['ok' => true]);
}
