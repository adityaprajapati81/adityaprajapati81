<?php
// ======================================================================
//  WORK SCHEDULER – SETTINGS
//  Fill in the values marked  <-- FILL IN  (see HOSTINGER-SETUP.md).
//  This file stays on the server: visitors can't open or download it.
// ======================================================================

return [

    // ---------- 1. Your Hostinger MySQL database ----------
    // hPanel → Websites → kraftcone.in → Databases → MySQL Databases
    'db_host' => '127.0.0.1',
    'db_name' => 'ws',
    'db_user' => 'root',
    'db_password' => '',
    // ↑ These are your LOCAL (XAMPP) values. Before uploading to Hostinger, change them to
    //   your Hostinger database name, username (both look like u123456789_...) and password.

    // ---------- 2. Uploaded video files ----------
    // The biggest file allowed (in MB). Hostinger also has its own limit:
    // hPanel → Advanced → PHP Configuration → upload_max_filesize / post_max_size.
    'max_upload_mb' => 500,
];
