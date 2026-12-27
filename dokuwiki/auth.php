<?php
// People are logged in to VoidCloud already. This tells DokuWiki who it is.
class auth_plugin_authvoidcloud extends \dokuwiki\Extension\AuthPlugin
{
    public function __construct()
    {
        parent::__construct();
        $this->cando['external'] = true;
        $this->cando['logout'] = false;
        $this->success = true;
    }
    public function trustExternal($user, $pass, $sticky = false)
    {
        global $USERINFO;
        $name = $_SERVER['HTTP_X_VOIDCLOUD_USER'] ?? '';
        if ($name === '') return false;
        $USERINFO = ['name' => ucfirst($name), 'mail' => '', 'grps' => ($_SERVER['HTTP_X_VOIDCLOUD_ADMIN'] ?? '') === '1' ? ['user', 'admin'] : ['user']];
        $_SERVER['REMOTE_USER'] = $name;
        $_SESSION[DOKU_COOKIE]['auth'] = ['user' => $name, 'info' => $USERINFO];
        return true;
    }
    public function getUserData($user, $requireGroups = true)
    {
        return preg_match('/^[a-z][a-z0-9-]{0,31}$/', $user) ? ['name' => ucfirst($user), 'mail' => '', 'grps' => ['user']] : false;
    }
}
