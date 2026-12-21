# Minecraft crash-looped for four days and nobody noticed

- **When:** 2026-10-11 to 2026-10-15
- **Impact:** The Minecraft server was down for about four days, and no backups were taken while it was down.
- **Data lost:** None. The world was never opened on the new version, so it was safe to go back.

## What happened

The server runs Paper in Docker using the `itzg/minecraft-server` image, with a second container (`itzg/mc-backup`) that takes a daily backup over RCON. The world uses Trek, a custom world-generation datapack.

In the Compose file, the version was set to `VERSION: LATEST`. On 2026-10-11 the container restarted, pulled Minecraft 26.3, and tried to load the world. Trek only supported up to 26.2, and it failed to load on 26.3:

```
unknown registry key minecraft:random_offset
```

The server exited, Docker's restart policy started it again, and it failed again. That repeated roughly every 30 seconds for four days.

The backup container needs RCON to pause saving and flush the world before it copies it. With no server to talk to, the backups quietly stopped too.

## How I found it

Nothing told me. I hadn't played for a few days, and when I tried to join on 2026-10-15 the server was down. There was no alert on the Minecraft port and no check on backup age, and this was before I had central logging, so the only way to find out was to try to play.

## Fix

1. Checked the logs to make sure the world had never loaded on 26.3. The last good start was on 26.2 on 2026-10-11. This mattered: Minecraft upgrades a world's data when it opens it, and going back to an older version after that isn't safe.
2. Pinned the version in the Compose file to `VERSION: "26.2"` and recreated the container.
3. The server started and the world loaded normally.

## Why it happened

- **`LATEST` is a moving target.** It's convenient until an upgrade breaks something you depend on. Here that was a datapack, and the players' launchers also have to match the server version.
- **A crash loop looks like "running".** Docker kept restarting the container, so it never stayed stopped. Anything that only checks "is the container up" would have said yes most of the time.
- **Backups failed silently.** The backup job depends on the server, but nothing checked that a new backup actually appeared.

## What changed

- [x] Minecraft is pinned to 26.2. I'll only upgrade once Trek supports the new version, and I'll do it on purpose, with a fresh backup first.
- [x] Backups moved to the NVMe (`/mnt/data/backups/minecraft`), so they no longer share a disk with the world.
- [x] Container logs now go to Loki and Grafana, so a crash loop is easy to see when I look.
- [ ] An Uptime Kuma check on port 25565 that alerts to Telegram.
- [ ] An alert when the newest backup is more than about 26 hours old.
- [x] A Minecraft Ansible role, so the pinned version lives in the repo instead of only on the server.

The last three are on the [roadmap](../roadmap.md).

## Lesson

Pin the versions of anything stateful, and alert on outcomes (the port answers, a new backup exists) rather than on whether a process exists.
