<?php
// The first person who manages the box and opens FreshRSS becomes the one who manages it.
if (!is_file(getenv('DATA_PATH') . '/applied_migrations.txt')) (function () {
	$say = function (int $code, string $why): never { http_response_code($code); header('Content-Type: text/plain; charset=utf-8'); header('Cache-Control: no-store'); exit($why); };
	if (($_SERVER['HTTP_X_VOIDCLOUD_ADMIN'] ?? '') !== '1') $say(503, 'Almost there. Whoever manages this box has to open FreshRSS once first.');
	$lock = fopen(getenv('DATA_PATH') . '/setup.lock', 'c'); flock($lock, LOCK_EX); clearstatcache();
	if (is_file(getenv('DATA_PATH') . '/applied_migrations.txt')) return;
	$user = $_SERVER['REMOTE_USER']; $cli = getenv('FRESH') . '/cli/';
	foreach ([['do-install.php', '--default-user', $user, '--auth-type', 'http_auth', '--environment', 'production', '--language', 'en', '--title', 'FreshRSS', '--db-type', 'sqlite', '--disable-update'], ['create-user.php', '--user', $user, '--language', 'en']] as $a) {
		$out = []; $a[0] = $cli . $a[0]; exec('php ' . implode(' ', array_map('escapeshellarg', $a)) . ' 2>&1', $out, $code);
		if ($code) { error_log('FreshRSS setup: ' . implode(' ', $out)); @unlink(getenv('DATA_PATH') . '/applied_migrations.txt'); $say(500, 'FreshRSS could not be set up: ' . end($out)); }
	}
})();
