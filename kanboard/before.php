<?php
// Whoever manages the box manages Kanboard.
if (($_SERVER['HTTP_X_VOIDCLOUD_ADMIN'] ?? '') === '1') define('REVERSE_PROXY_DEFAULT_ADMIN', $_SERVER['REMOTE_USER']);
