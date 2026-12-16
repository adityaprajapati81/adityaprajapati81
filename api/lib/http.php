<?php
// Small helpers for reading requests and sending answers.

// The JSON the website sent, as an array
function body(): array
{
    static $data = null;
    if ($data === null) {
        $data = json_decode(file_get_contents('php://input') ?: '', true);
        if (!is_array($data)) $data = [];
    }
    return $data;
}

// Send an answer as JSON and stop
function send($data, int $status = 200): void
{
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

// Send an error message (the website shows it to the person) and stop
//   400 = wrong data, 401 = not logged in, 403 = not allowed, 404 = not found, 409 = conflict
function send_error(string $message, int $status = 400): void
{
    send(['error' => $message], $status);
}

// A value from the request, as trimmed text
function text_value(array $data, string $key): string
{
    return trim((string) ($data[$key] ?? ''));
}

// A random code, e.g. for login sessions (64 letters/numbers)
function random_code(): string
{
    return bin2hex(random_bytes(32));
}
