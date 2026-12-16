<?php
// The Work Scheduler API: every request to /api/... comes here (see .htaccess)
// and is sent to the right function.
declare(strict_types=1);

require __DIR__ . '/lib/http.php';
require __DIR__ . '/lib/db.php';
require __DIR__ . '/lib/auth.php';
require __DIR__ . '/lib/access.php';
require __DIR__ . '/lib/team.php';
require __DIR__ . '/lib/records.php';
require __DIR__ . '/lib/files.php';

// PHP warnings must never be printed into the answer (it would break it): they go to the log
ini_set('display_errors', '0');
ini_set('log_errors', '1');

// true when testing on your own computer (php -S 127.0.0.1:8000 ...):
// then the real error is shown on screen, to find problems quickly.
// On Hostinger visitors only get a short message; the details go to the error log.
function is_local_test(): bool
{
    return in_array($_SERVER['REMOTE_ADDR'] ?? '', ['127.0.0.1', '::1'], true);
}

function server_problem(string $details): void
{
    error_log('Work Scheduler error: ' . $details);
    $message = 'Something went wrong on the server. Please try again.';
    if (is_local_test()) $message .= ' [Details for testing: ' . $details . ']';
    send_error($message, 500);
}

// Any unexpected problem
set_exception_handler(function (Throwable $e) {
    server_problem($e->getMessage() . ' in ' . basename($e->getFile()) . ':' . $e->getLine());
});

// Even a PHP crash (e.g. a missing PHP extension) gets a readable answer
register_shutdown_function(function () {
    $e = error_get_last();
    if ($e && in_array($e['type'], [E_ERROR, E_PARSE, E_CORE_ERROR, E_COMPILE_ERROR], true)) {
        if (ob_get_length()) ob_clean();
        server_problem($e['message'] . ' in ' . basename($e['file']) . ':' . $e['line']);
    }
});

// The part of the address after /api/, e.g. "records/clients/5"
$path = parse_url($_SERVER['REQUEST_URI'] ?? '', PHP_URL_PATH) ?: '';
$path = trim(preg_replace('#^.*?/api/#', '', $path . '/', 1), '/');
$parts = $path === '' ? [] : explode('/', $path);
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$route = "$method " . implode('/', array_slice($parts, 0, 2));
$id = isset($parts[2]) && ctype_digit($parts[2]) ? (int) $parts[2] : null;

switch (true) {
    // ----- accounts -----
    case $route === 'POST auth/signup': signup();
    case $route === 'GET auth/plan-info' && isset($parts[2]): plan_info($parts[2]);
    case $route === 'GET team/join-code': join_code_get();
    case $route === 'POST team/join-code': join_code_renew();
    case $route === 'POST auth/login': login();
    case $route === 'POST auth/logout': logout();
    case $route === 'GET auth/me': me();

    // ----- team -----
    case $route === 'GET team' && count($parts) === 1: team_list();
    case $route === 'POST team' && count($parts) === 1: team_create();
    case $method === 'PATCH' && ($parts[0] ?? '') === 'team' && isset($parts[1]) && ctype_digit($parts[1]): team_update((int) $parts[1]);
    case $method === 'DELETE' && ($parts[0] ?? '') === 'team' && isset($parts[1]) && ctype_digit($parts[1]): team_remove((int) $parts[1]);

    // ----- work data -----
    case ($parts[0] ?? '') === 'records' && isset($parts[1]) && $id === null && count($parts) === 2 && $method === 'GET': records_list($parts[1]);
    case ($parts[0] ?? '') === 'records' && isset($parts[1]) && $id === null && count($parts) === 2 && $method === 'POST': records_create($parts[1]);
    case ($parts[0] ?? '') === 'records' && $id !== null && $method === 'PATCH': records_update($parts[1], $id);
    case ($parts[0] ?? '') === 'records' && $id !== null && $method === 'DELETE': records_delete($parts[1], $id);
    case ($parts[0] ?? '') === 'link' && count($parts) === 3 && $method === 'GET': link_open($parts[1], $parts[2]);

    // ----- files -----
    case $route === 'POST files' && count($parts) === 1: file_upload();
    case ($parts[0] ?? '') === 'files' && isset($parts[1]) && ctype_digit($parts[1]) && $method === 'GET': file_download((int) $parts[1]);
    case ($parts[0] ?? '') === 'files' && isset($parts[1]) && ctype_digit($parts[1]) && $method === 'DELETE': file_delete((int) $parts[1]);
}

send_error('Not found', 404);
