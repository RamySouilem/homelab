# Minecraft mods

The server runs Fabric 26.2 with one mod, [Pathmaker](https://www.curseforge.com/minecraft/mc-mods/pathmaker-creative), which draws natural-looking paths between a few points. It adds its own items, so **every player needs it too**, not only the server.

## Before the first deploy

Pathmaker's license doesn't allow sharing the jar in this repo, so copy it over by hand:

```bash
ssh ramy@debian mkdir -p minecraft/mods
scp pathmaker-0.6.1-mc26.2.jar ramy@debian:minecraft/mods/
```

The role checks its checksum and stops if the file is missing or different. The first run also takes a fresh backup, stops the server and copies the world settings that Paper keeps in a different folder. The server is down for a few minutes.

## On each player's PC

1. Install [Fabric Loader](https://fabricmc.net/use/) for Minecraft 26.2.
2. Put [Fabric API for 26.2](https://modrinth.com/mod/fabric-api/version/0.154.0+26.2) and the Pathmaker jar in the `mods` folder of the game directory (`%appdata%\.minecraft\mods` with the standard launcher).
3. Start the game with the Fabric profile and join as usual.

## Using the wand

Craft the Path Wand from a stick, paper, gravel and a diamond, or type `/pathmaker` as an operator.

- **Right-click** the ground to add points, **left-click** a point to remove it
- **Hold right-click** on the line to pull a curve into it, and **scroll** on a point to sharpen or round the bend
- **Sneak + right-click** for the menu: pick a style and build

In survival it uses the blocks in your inventory and your shovel, and a built path can't be undone. In creative, building needs operator rights, and undo works until the server restarts.

## Going back to Paper

Stop the server, restore the backup taken just before the switch from `/mnt/data/backups/minecraft`, revert the change that introduced Fabric, and run the role again. Anything built since then is lost, so decide early.
