<?php
// What PHP's web server does with each request to an app: only the scripts and files on its list, and only for visitors VoidCloud let in.
(function () {
	$no = function (int $code, string $why): never { http_response_code($code); header('Content-Type: text/plain; charset=utf-8'); header('Cache-Control: no-store'); exit($why); };
	$key = (string) getenv('VOIDCLOUD_KEY');
	if ($key === '' || !hash_equals($key, $_SERVER['HTTP_X_VOIDCLOUD_KEY'] ?? '')) $no(403, 'Open this app from VoidCloud.');
	$user = $_SERVER['HTTP_X_VOIDCLOUD_USER'] ?? '';
	if (!preg_match('/^[a-z][a-z0-9-]{0,31}$/', $user)) $no(403, 'Log in to VoidCloud first.');
	$path = rawurldecode((string) parse_url('http://x' . $_SERVER['REQUEST_URI'], PHP_URL_PATH));
	if ($path === '' || $path[0] !== '/' || preg_match('~\0|\\\\|//|/\.~', $path)) $no(404, 'Not found.');
	$root = (string) realpath(getenv('SERVE_ROOT'));
	if (preg_match('~^(.*?\.php)(/.*)?$~', $path, $m)) [$file, $info] = [$m[1], $m[2] ?? ''];
	else [$file, $info] = [str_ends_with($path, '/') ? $path . 'index.php' : $path, ''];
	if (!str_ends_with($file, '.php') && is_dir($root . $file)) { header("Location: $path/"); http_response_code(301); exit; }
	if (str_ends_with($file, '.php')) {
		if (!preg_match('~' . getenv('SERVE_SCRIPTS') . '~', $file) || !is_file($root . $file)) $no(404, 'Not found.');
		$host = $_SERVER['HTTP_HOST'] ?? 'localhost'; $port = parse_url('http://' . $host, PHP_URL_PORT) ?: 80;
		unset($_SERVER['PATH_INFO'], $_SERVER['PHP_AUTH_USER'], $_SERVER['PHP_AUTH_PW'], $_SERVER['HTTP_AUTHORIZATION'], $_SERVER['HTTP_REMOTE_USER'], $_SERVER['HTTP_X_WEBAUTH_USER']);
		$_SERVER = array_merge($_SERVER, ['REMOTE_USER' => $user, 'SCRIPT_NAME' => $file, 'SCRIPT_FILENAME' => $root . $file, 'PHP_SELF' => $file . $info, 'DOCUMENT_ROOT' => $root, 'SERVER_PORT' => (string) $port, 'SERVER_NAME' => (string) parse_url('http://' . $host, PHP_URL_HOST)]);
		if ($info !== '') $_SERVER['PATH_INFO'] = $info;
		$GLOBALS['_serve'] = $root . $file; return;
	}
	$types = ['css' => 'text/css', 'js' => 'text/javascript', 'mjs' => 'text/javascript', 'json' => 'application/json', 'webmanifest' => 'application/manifest+json', 'map' => 'application/json', 'svg' => 'image/svg+xml', 'png' => 'image/png', 'gif' => 'image/gif', 'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'webp' => 'image/webp', 'avif' => 'image/avif', 'ico' => 'image/x-icon', 'woff' => 'font/woff', 'woff2' => 'font/woff2', 'ttf' => 'font/ttf', 'eot' => 'application/vnd.ms-fontobject', 'mp3' => 'audio/mpeg', 'ogg' => 'audio/ogg', 'wav' => 'audio/wav'];
	$real = realpath($root . $file); $type = $types[strtolower(pathinfo($file, PATHINFO_EXTENSION))] ?? '';
	if ($type === '' || $real === false || !str_starts_with($real, $root . '/') || !is_file($real) || !preg_match('~' . getenv('SERVE_STATIC') . '~', $file)) $no(404, 'Not found.');
	$tag = '"' . dechex(filemtime($real)) . '-' . dechex(filesize($real)) . '"';
	header("ETag: $tag"); header('Cache-Control: private, max-age=86400'); header('X-Content-Type-Options: nosniff');
	if (($_SERVER['HTTP_IF_NONE_MATCH'] ?? '') === $tag) { http_response_code(304); exit; }
	header("Content-Type: $type"); header('Content-Length: ' . filesize($real));
	if ($_SERVER['REQUEST_METHOD'] !== 'HEAD') readfile($real);
	exit;
})();
if (getenv('SERVE_BEFORE')) require getenv('SERVE_BEFORE');
chdir(dirname($_serve));
require $_serve;
