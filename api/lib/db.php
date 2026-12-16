<?php
// The database connection and the tables.
// The tables are created automatically the first time the site is used
// (CREATE TABLE IF NOT EXISTS), so nothing has to be imported in phpMyAdmin.

function settings(): array
{
    static $config = null;
    if ($config === null) {
        $config = require __DIR__ . '/../config.php';
        // Only when testing on your OWN computer (php -S 127.0.0.1:8000 ...):
        // config.local.php replaces some settings (your local database, codes written to a file).
        // On Hostinger visitors never come from 127.0.0.1, so this file is ignored there,
        // even if it was uploaded by mistake.
        $onMyComputer = PHP_SAPI === 'cli-server'
            && in_array($_SERVER['REMOTE_ADDR'] ?? '', ['127.0.0.1', '::1'], true);
        if ($onMyComputer && is_file(__DIR__ . '/../config.local.php')) {
            $config = array_merge($config, require __DIR__ . '/../config.local.php');
        }
    }
    return $config;
}

function db(): PDO
{
    static $pdo = null;
    if ($pdo !== null) return $pdo;

    $c = settings();
    try {
        $pdo = new PDO(
            "mysql:host={$c['db_host']};dbname={$c['db_name']};charset=utf8mb4",
            $c['db_user'],
            $c['db_password'],
            [
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
                PDO::ATTR_EMULATE_PREPARES => false,
            ]
        );
    } catch (PDOException $e) {
        error_log('Work Scheduler database connection failed: ' . $e->getMessage());
        $message = "The Work Scheduler can't connect to its database. Check the database settings in api/config.php.";
        // On your own computer: say exactly what went wrong, and which settings were used
        if (PHP_SAPI === 'cli-server') {
            $message .= " [Details for testing: " . $e->getMessage()
                . " | used: host={$c['db_host']}, database={$c['db_name']}, user={$c['db_user']}"
                . (is_file(__DIR__ . '/../config.local.php') ? ' (from config.local.php)' : ' (config.local.php NOT found)') . ']';
        }
        send_error($message, 500);
    }
    create_tables($pdo);
    return $pdo;
}

function create_tables(PDO $pdo): void
{
    // A business (one per "Create Account")
    $pdo->exec("CREATE TABLE IF NOT EXISTS accounts (
        id INT AUTO_INCREMENT PRIMARY KEY,
        business_name VARCHAR(200) NOT NULL,
        business_category VARCHAR(100) NOT NULL,
        owner_name VARCHAR(100) NOT NULL,
        phone VARCHAR(20) NOT NULL,
        email VARCHAR(200) NOT NULL,
        logo MEDIUMTEXT,
        created_at DATETIME NOT NULL
    ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci");

    // The people who log in: the admin (business owner), the team members and clients
    // (role: admin, shooter, editor, social or client)
    $pdo->exec("CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        account_id INT NOT NULL,
        role VARCHAR(20) NOT NULL,
        name VARCHAR(100) NOT NULL,
        phone VARCHAR(20) NOT NULL DEFAULT '',
        email VARCHAR(200) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL,
        active TINYINT NOT NULL DEFAULT 1,
        created_at DATETIME NOT NULL,
        INDEX (account_id)
    ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci");

    // Who is logged in (one row per login; only a fingerprint of the login code is saved)
    $pdo->exec("CREATE TABLE IF NOT EXISTS sessions (
        token_hash CHAR(64) PRIMARY KEY,
        user_id INT NOT NULL,
        created_at DATETIME NOT NULL,
        expires_at DATETIME NOT NULL,
        INDEX (user_id)
    ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci");

    // All the work data (clients, plans, bookings, teams, edit jobs, notifications).
    // Each row belongs to one business (account_id). The details are kept as JSON in "data".
    // tok_a / tok_b: the private link codes, so a link can be found quickly.
    $pdo->exec("CREATE TABLE IF NOT EXISTS records (
        id BIGINT AUTO_INCREMENT PRIMARY KEY,
        account_id INT NOT NULL,
        collection VARCHAR(20) NOT NULL,
        tok_a VARCHAR(80) NULL,
        tok_b VARCHAR(80) NULL,
        data LONGTEXT NOT NULL,
        created_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        INDEX (account_id, collection),
        INDEX (tok_a),
        INDEX (tok_b)
    ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci");

    // Columns added later (added here to databases made before)
    add_column_if_missing($pdo, 'accounts', 'join_code', 'VARCHAR(20) NULL UNIQUE');  // the business join code
    add_column_if_missing($pdo, 'users', 'client_id', 'BIGINT NULL');                  // a client login → their client

    // Uploaded files (the files themselves are in api/uploads/)
    $pdo->exec("CREATE TABLE IF NOT EXISTS files (
        id INT AUTO_INCREMENT PRIMARY KEY,
        account_id INT NOT NULL,
        stored_name VARCHAR(100) NOT NULL,
        original_name VARCHAR(255) NOT NULL,
        size BIGINT NOT NULL,
        created_at DATETIME NOT NULL,
        INDEX (account_id)
    ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci");
}

// Adds a column to a table if it isn't there yet (works on MySQL and MariaDB)
function add_column_if_missing(PDO $pdo, string $table, string $column, string $definition): void
{
    $q = $pdo->prepare('SELECT COUNT(*) FROM information_schema.COLUMNS
                        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ? AND COLUMN_NAME = ?');
    $q->execute([$table, $column]);
    if ((int) $q->fetchColumn() === 0) {
        $pdo->exec("ALTER TABLE `$table` ADD COLUMN `$column` $definition");
    }
}

function now(): string
{
    return gmdate('Y-m-d H:i:s');
}