<?php
// Accounts: Create Account (with the email code), Log in, Log out, and "who is this?".
//
// Passwords are saved only as a secure fingerprint (password_hash), never as text.
// A login gives the browser a random login code; only its fingerprint is saved.

const SESSION_DAYS = 30;     // stay logged in this long

// Free personal email services: an account must use a business email
const PERSONAL_EMAIL_DOMAINS = [
    'gmail.com', 'googlemail.com', 'yahoo.com', 'yahoo.in', 'yahoo.co.in', 'ymail.com', 'rocketmail.com',
    'outlook.com', 'outlook.in', 'hotmail.com', 'hotmail.co.in', 'live.com', 'live.in', 'msn.com',
    'icloud.com', 'me.com', 'mac.com', 'rediffmail.com', 'rediff.com', 'aol.com', 'proton.me',
    'protonmail.com', 'pm.me', 'zoho.com', 'zohomail.com', 'zohomail.in', 'gmx.com', 'gmx.net',
    'mail.com', 'yandex.com', 'yandex.ru', 'tutanota.com', 'tuta.io', 'inbox.com', 'fastmail.com',
];

function is_valid_email(string $email): bool
{
    return (bool) filter_var($email, FILTER_VALIDATE_EMAIL);
}

function is_personal_email(string $email): bool
{
    $domain = strtolower(substr(strrchr($email, '@') ?: '', 1));
    return in_array($domain, PERSONAL_EMAIL_DOMAINS, true);
}

// The rules of a strong password (the same as the Create Account page shows)
function is_strong_password(string $p): bool
{
    return strlen($p) >= 8 && preg_match('/[A-Z]/', $p) && preg_match('/[a-z]/', $p)
        && preg_match('/[0-9]/', $p) && preg_match('/[^A-Za-z0-9]/', $p);
}

function is_valid_phone(string $phone): bool
{
    return (bool) preg_match('/^[6-9][0-9]{9}$/', $phone);
}

function email_in_use(string $email): bool
{
    $q = db()->prepare('SELECT 1 FROM users WHERE email = ?');
    $q->execute([$email]);
    return (bool) $q->fetchColumn();
}

// ---------- Create Account ----------
// One Create Account page for every role:
//   admin (business owner) → creates a NEW business; business email only
//   shooter / editor / social / client → joins an existing business with its JOIN CODE
//     (the admin finds the code on the Team tab and sends it to the person)

const ROLE_NAMES = ['admin' => 'Admin', 'shooter' => 'Shooter', 'editor' => 'Editor', 'social' => 'Social Media', 'client' => 'Client'];

function signup(): void
{
    $d = body();
    $role = text_value($d, 'role') ?: 'admin';
    if (!array_key_exists($role, ROLE_NAMES)) send_error('Choose who you are');
    if ($role === 'admin') {
        signup_business($d);
    } else {
        signup_with_join_code($d, $role);
    }
}

// The common checks: name, phone, email, password
function check_person(string $name, string $phone, string $email, string $password, string $nameMessage): void
{
    if (mb_strlen($name) < 2) send_error($nameMessage);
    if (!is_valid_phone($phone)) send_error('Enter a 10-digit mobile number');
    if (!is_valid_email($email)) send_error('Enter a valid email, e.g. name@business.com');
}

// The business owner creates a new business (and is its ADMIN)
function signup_business(array $d): void
{
    $details = [
        'businessName' => text_value($d, 'businessName'),
        'businessCategory' => text_value($d, 'businessCategory'),
        'ownerName' => text_value($d, 'ownerName'),
        'phone' => text_value($d, 'phone'),
        'email' => strtolower(text_value($d, 'email')),
        'logo' => (string) ($d['logo'] ?? ''),
    ];
    $password = (string) ($d['password'] ?? '');

    if (mb_strlen($details['businessName']) < 2) send_error('Enter the business name');
    if ($details['businessCategory'] === '') send_error('Choose the business category');
    check_person($details['ownerName'], $details['phone'], $details['email'], $password, "Enter the owner's name");
    if (is_personal_email($details['email'])) {
        send_error('Please use your business email (e.g. info@yourbusiness.com), not a personal Gmail, Yahoo, Outlook or similar address.');
    }
    if (email_in_use($details['email'])) send_error('An account with this email already exists. Please log in.', 409);
    if (!is_strong_password($password)) send_error("The password doesn't follow all the rules");
    if ($details['logo'] !== '' && (!str_starts_with($details['logo'], 'data:image/') || strlen($details['logo']) > 600000)) {
        send_error('The logo image is not valid. Please choose it again.');
    }

    $pdo = db();
    $pdo->beginTransaction();
    $pdo->prepare('INSERT INTO accounts (business_name, business_category, owner_name, phone, email, logo, join_code, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
        ->execute([$details['businessName'], $details['businessCategory'], $details['ownerName'],
                   $details['phone'], $details['email'], $details['logo'], unused_join_code(), now()]);
    $accountId = (int) $pdo->lastInsertId();
    // The business owner is the account's ADMIN
    $pdo->prepare('INSERT INTO users (account_id, role, name, phone, email, password_hash, active, created_at)
                   VALUES (?, "admin", ?, ?, ?, ?, 1, ?)')
        ->execute([$accountId, $details['ownerName'], $details['phone'], $details['email'],
                   password_hash($password, PASSWORD_DEFAULT), now()]);
    $pdo->commit();

    send(['ok' => true, 'role' => 'admin', 'email' => $details['email']]);
}

// A shooter, editor, social media person or client joins a business with its join code
function signup_with_join_code(array $d, string $role): void
{
    $name = text_value($d, 'name');
    $phone = text_value($d, 'phone');
    $email = strtolower(text_value($d, 'email'));
    $password = (string) ($d['password'] ?? '');
    $clientBusiness = text_value($d, 'clientBusinessName'); // only for clients
    // A client coming from their PLAN LINK: the link tells which business and which client,
    // so no join code (and no business name) is needed
    $planToken = $role === 'client' ? text_value($d, 'planToken') : '';

    check_person($name, $phone, $email, $password, 'Enter your name');
    if ($role === 'client' && $planToken === '' && mb_strlen($clientBusiness) < 2) send_error('Enter your business name');
    if (!is_strong_password($password)) send_error("The password doesn't follow all the rules");

    $planClientId = null;
    if ($planToken !== '') {
        $planRow = find_link_record('plan', $planToken);
        if (!$planRow) send_error('This plan link is not valid. Please ask the business for a new link.');
        $q = db()->prepare('SELECT * FROM accounts WHERE id = ?');
        $q->execute([$planRow['account_id']]);
        $account = $q->fetch();
        $planClientId = (int) (record_out($planRow)['clientId'] ?? 0);
        $taken = db()->prepare('SELECT 1 FROM users WHERE account_id = ? AND client_id = ? AND active = 1');
        $taken->execute([$account['id'], $planClientId]);
        if ($taken->fetchColumn()) send_error('An account for this client already exists. Please log in.', 409);
    } else {
        $account = find_account_by_join_code(text_value($d, 'joinCode'));
        if (!$account) {
            sleep(1); // slows down guessing codes
            send_error('This join code is not valid. Please check it with the business owner.');
        }
    }
    if (email_in_use($email)) send_error('An account with this email already exists. Please log in.', 409);

    $pdo = db();
    $pdo->beginTransaction();
    $clientId = null;
    if ($planClientId) $clientId = $planClientId;
    elseif ($role === 'client') $clientId = client_record_for($pdo, (int) $account['id'], $name, $clientBusiness, $phone, $email);
    $pdo->prepare('INSERT INTO users (account_id, role, name, phone, email, password_hash, active, client_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)')
        ->execute([$account['id'], $role, $name, $phone, $email, password_hash($password, PASSWORD_DEFAULT), $clientId, now()]);
    $pdo->commit();

    send(['ok' => true, 'role' => $role, 'email' => $email, 'businessName' => $account['business_name']], 201);
}

// A client's login is connected to their entry in the Clients list.
// If the admin already registered this client (same email or phone), that entry is used;
// otherwise a new client is added to the Clients list.
function client_record_for(PDO $pdo, int $accountId, string $name, string $business, string $phone, string $email): int
{
    $taken = $pdo->prepare('SELECT client_id FROM users WHERE account_id = ? AND client_id IS NOT NULL AND active = 1');
    $taken->execute([$accountId]);
    $takenIds = array_map('intval', $taken->fetchAll(PDO::FETCH_COLUMN));

    foreach (all_records($accountId, 'clients') as $c) {
        if (in_array($c['id'], $takenIds, true)) continue;
        if (strtolower(trim($c['email'] ?? '')) === $email || preg_replace('/\D/', '', $c['phone'] ?? '') === $phone) {
            return $c['id'];
        }
    }
    $data = [
        'businessName' => $business, 'businessType' => '', 'contactPerson' => $name,
        'phone' => $phone, 'email' => $email, 'city' => '',
        'status' => 'Registered', 'createdAt' => gmdate('c'), 'signedUpThemselves' => true,
    ];
    $pdo->prepare('INSERT INTO records (account_id, collection, data, created_at, updated_at) VALUES (?, "clients", ?, ?, ?)')
        ->execute([$accountId, json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), now(), now()]);
    $clientId = (int) $pdo->lastInsertId();
    $pdo->prepare('INSERT INTO records (account_id, collection, data, created_at, updated_at) VALUES (?, "notifications", ?, ?, ?)')
        ->execute([$accountId, json_encode(['message' => "New client $business ($name) created an account.",
                   'link' => '/clients', 'read' => false, 'createdAt' => gmdate('c')], JSON_UNESCAPED_UNICODE), now(), now()]);
    return $clientId;
}

// GET /api/auth/plan-info/{code} → for the Create Account / Login pages opened from a plan
// link: the business name and the client's name (nothing private)
function plan_info(string $code): void
{
    $row = find_link_record('plan', $code);
    if (!$row) send_error('This plan link is not valid. Please ask the business for a new link.', 404);
    $q = db()->prepare('SELECT business_name FROM accounts WHERE id = ?');
    $q->execute([$row['account_id']]);
    $clientId = (int) (record_out($row)['clientId'] ?? 0);
    $client = null;
    foreach (all_records((int) $row['account_id'], 'clients') as $c) if ($c['id'] === $clientId) $client = $c;
    send([
        'businessName' => $q->fetchColumn(),
        'clientBusinessName' => $client['businessName'] ?? '',
        'contactPerson' => $client['contactPerson'] ?? '',
    ]);
}

// ---------- The business join code ----------
// e.g. "K7QM-3XRA". Typed in any case, with or without the dash.

function normalize_join_code(string $code): string
{
    return strtoupper(preg_replace('/[^A-Za-z0-9]/', '', $code));
}

function unused_join_code(): string
{
    $letters = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'; // no 0/O, 1/I/L: easy to read out
    do {
        $code = '';
        for ($i = 0; $i < 8; $i++) $code .= $letters[random_int(0, strlen($letters) - 1)];
        $q = db()->prepare('SELECT 1 FROM accounts WHERE join_code = ?');
        $q->execute([$code]);
    } while ($q->fetchColumn());
    return $code;
}

function find_account_by_join_code(string $code): ?array
{
    $code = normalize_join_code($code);
    if (strlen($code) !== 8) return null;
    $q = db()->prepare('SELECT * FROM accounts WHERE join_code = ?');
    $q->execute([$code]);
    return $q->fetch() ?: null;
}

// "K7QM3XRA" → "K7QM-3XRA" (easier to read)
function show_join_code(string $code): string
{
    return substr($code, 0, 4) . '-' . substr($code, 4);
}

// GET /api/team/join-code → the admin's join code (made the first time, for older accounts)
function join_code_get(): void
{
    $admin = require_admin();
    $q = db()->prepare('SELECT join_code FROM accounts WHERE id = ?');
    $q->execute([$admin['account_id']]);
    $code = $q->fetchColumn();
    if (!$code) {
        $code = unused_join_code();
        db()->prepare('UPDATE accounts SET join_code = ? WHERE id = ?')->execute([$code, $admin['account_id']]);
    }
    send(['code' => show_join_code($code)]);
}

// POST /api/team/join-code → a new code; the old one stops working (people who already
// joined stay in)
function join_code_renew(): void
{
    $admin = require_admin();
    $code = unused_join_code();
    db()->prepare('UPDATE accounts SET join_code = ? WHERE id = ?')->execute([$code, $admin['account_id']]);
    send(['code' => show_join_code($code)]);
}

// ---------- Log in / out ----------

function login(): void
{
    $d = body();
    $email = strtolower(text_value($d, 'email'));
    $password = (string) ($d['password'] ?? '');

    $q = db()->prepare('SELECT * FROM users WHERE email = ? AND active = 1');
    $q->execute([$email]);
    $user = $q->fetch();
    if (!$user || !password_verify($password, $user['password_hash'])) {
        sleep(1); // slows down password guessing
        send_error('The email or password is wrong.', 401);
    }

    // The Login page asks "Log in as" (Admin, Shooter, ...). It must match the account.
    $asRole = text_value($d, 'role');
    if ($asRole !== '' && $asRole !== $user['role']) {
        $real = ROLE_NAMES[$user['role']] ?? $user['role'];
        send_error("This account is registered as $real. Please choose \"$real\" and log in again.", 403);
    }

    $token = random_code();
    db()->prepare('INSERT INTO sessions (token_hash, user_id, created_at, expires_at)
                   VALUES (?, ?, UTC_TIMESTAMP(), DATE_ADD(UTC_TIMESTAMP(), INTERVAL ? DAY))')
        ->execute([hash('sha256', $token), $user['id'], SESSION_DAYS]);
    send(['token' => $token, 'me' => me_data($user)]);
}

function logout(): void
{
    $token = auth_token();
    if ($token !== '') db()->prepare('DELETE FROM sessions WHERE token_hash = ?')->execute([hash('sha256', $token)]);
    send(['ok' => true]);
}

function me(): void
{
    $user = current_user();
    if (!$user) send_error('Please log in.', 401);
    send(me_data($user));
}

// The logged-in person and their business, as the website needs them
function me_data(array $user): array
{
    $q = db()->prepare('SELECT * FROM accounts WHERE id = ?');
    $q->execute([$user['account_id']]);
    $a = $q->fetch();
    return [
        'user' => [
            'id' => (int) $user['id'], 'name' => $user['name'], 'role' => $user['role'],
            'email' => $user['email'], 'phone' => $user['phone'],
            'clientId' => $user['client_id'] !== null ? (int) $user['client_id'] : null,
        ],
        'account' => [
            'id' => (int) $a['id'], 'businessName' => $a['business_name'], 'businessCategory' => $a['business_category'],
            'ownerName' => $a['owner_name'], 'phone' => $a['phone'], 'email' => $a['email'],
            'logo' => $a['logo'] ?? '', 'createdAt' => str_replace(' ', 'T', $a['created_at']) . 'Z',
        ],
    ];
}

// The login code the browser sent (in the X-Auth-Token header, or ?auth= for downloads)
function auth_token(): string
{
    return trim($_SERVER['HTTP_X_AUTH_TOKEN'] ?? ($_GET['auth'] ?? ''));
}

// The logged-in person (or null)
function current_user(): ?array
{
    static $user = false;
    if ($user !== false) return $user;
    $user = null;
    $token = auth_token();
    if ($token === '') return null;
    $q = db()->prepare('SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
                        WHERE s.token_hash = ? AND s.expires_at > UTC_TIMESTAMP() AND u.active = 1');
    $q->execute([hash('sha256', $token)]);
    $user = $q->fetch() ?: null;
    return $user;
}

function require_user(): array
{
    $user = current_user();
    if (!$user) send_error('Please log in.', 401);
    return $user;
}

function require_admin(): array
{
    $user = require_user();
    if ($user['role'] !== 'admin') send_error('Only the admin can do this.', 403);
    return $user;
}
