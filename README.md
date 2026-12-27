# VoidCloud apps

The ready-made apps of [VoidCloud](https://github.com/VoidCloud-uk/VoidCloud). Every box gets its store from the `main` branch of this project, so what lands here reaches the boxes within six hours.

| Path | What |
|---|---|
| `apps.json` | The shelves of the store, and the oldest VoidCloud these apps work with |
| `kit/` | What the apps share. A copy goes into each installed app |
| `<app>/voidcloud.json` | Title, version, settings, and what the store says |
| `<app>/main.py`, `app.js` | The app and its page |

Raise `version` in an app's `voidcloud.json` when you change it, and boxes offer the update. After a change in `kit/`, raise it in every app. Only files directly in an app's folder reach the box.

A push to any branch called `next` or `main` installs the big apps on fresh computers, starts them, and for games makes a world.

How to make an app: [docs/MODULES.md](https://github.com/VoidCloud-uk/VoidCloud/blob/main/docs/MODULES.md). The tests are in the VoidCloud project: clone this one into it as `apps/`, then run `sh tests/run.sh`.

## Made by others

Most apps are fetched from their makers when someone installs them: FreshRSS, Kanboard, DokuWiki, ntfy, Navidrome, Jellyfin, Gitea, code-server, Stirling PDF, Node-RED, OctoPrint, Zigbee2MQTT, TShock, Factorio, ttyd and the Linux systems, each only used if it is exactly the known version. Paper, Purpur, Fabric, Minecraft and games from Steam always come in their newest version. Kiwix, Radicale and PHP come from Debian. `minecraft/cuberite.tar.gz` is [Cuberite](https://cuberite.org), under the Apache License 2.0. All of them belong to their makers and keep their own licences.

## Licence

[MIT](LICENSE), for everything here except `minecraft/cuberite.tar.gz` and the programs named under "Made by others".
