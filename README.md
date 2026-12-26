# homelab

[![Lint](https://github.com/RamySouilem/homelab/actions/workflows/lint.yml/badge.svg)](https://github.com/RamySouilem/homelab/actions/workflows/lint.yml)
[![Secret scan](https://github.com/RamySouilem/homelab/actions/workflows/secret-scan.yml/badge.svg)](https://github.com/RamySouilem/homelab/actions/workflows/secret-scan.yml)
[![Server status](https://healthchecks.io/b/2/564d39bf-a7d4-4f43-8d73-122c53032a6b.svg)](docs/heartbeat.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

My home server is an old ASUS laptop running Debian. It does DNS and DHCP for everyone in the house and runs a handful of self-hosted apps. I set it up by hand first. This repo is me rewriting all of that as Ansible, so I can rebuild the machine from a fresh install with one command instead of from memory.

```
ansible-playbook site.yml --ask-vault-pass -K
```

It's a work in progress. The [roadmap](docs/roadmap.md) lists what's still done by hand.

![Grafana dashboard with journal and container logs](docs/images/grafana.png)
*Grafana, with the logs from every service and container in one place*

| | |
|---|---|
| ![CasaOS dashboard](docs/images/casaos.png) | ![AdGuard Home](docs/images/adguard.png) |
| CasaOS, my at-a-glance dashboard | AdGuard Home, DNS and ad blocking for the house |
| ![Offline world map](docs/images/world-map.png) | ![Kiwix](docs/images/kiwix.png) |
| An offline world map (MapLibre + Protomaps) | Offline Wikipedia and iFixit with Kiwix |

![Minecraft world](docs/images/minecraft.jpg)
*The Minecraft server, a Paper world with the Trek world-generation datapack*

## What's on it

- **Hardware:** ASUS X541U, 2 cores, 8 GB RAM, a 500 GB HDD for the OS and a 512 GB NVMe over USB for backups and data
- **AdGuard Home:** DNS and DHCP for the whole house
- **Tailscale:** remote access, so there are no open ports on the router
- **Minecraft** with daily backups, shared with friends through a playit.gg tunnel
- **Kiwix** and an **offline world map**
- **Home Assistant**, controlling a WiZ lamp entirely over the LAN
- **Uptime Kuma** for alerts to Telegram, and **Grafana + Loki** for logs

Since the server hands out IP addresses, a bad change takes the whole house offline, not just the server. That's the reason for most of the habits further down.

```mermaid
flowchart TB
    Internet(("Internet"))
    Me["My phone and laptop<br/>away from home"]
    Players["Minecraft players"]
    Playit["playit.gg"]

    Internet --- Router["ISP router<br/>DHCP off, no port forwards"]
    Me -- "Tailscale (WireGuard)" --> TS
    Players --> Playit
    Playit -. "tunnel opened from inside" .-> PL

    subgraph LAN["Home LAN 192.168.100.0/24"]
        Router
        Devices["Phones, PCs, TV"]
        Lamp["WiZ lamp"]
        subgraph Server["Debian server 192.168.100.10"]
            UFW{"ufw<br/>default deny"}
            TS["tailscale0<br/>trusted, exit node"]
            AG["AdGuard Home<br/>DNS + DHCP"]
            HA["Home Assistant<br/>port 8123"]
            PL["playit agent"]
            Apps["Docker apps<br/>Minecraft, Kiwix, map, Uptime Kuma"]
        end
    end

    Devices -- "DNS, DHCP, SSH, web UIs<br/>LAN allow-list only" --> UFW
    Lamp -- "state updates, UDP 38900<br/>only from the lamp's IP" --> UFW
    UFW --> AG
    UFW --> HA
    TS --> Apps
    PL --> Apps
    Devices -. "published Docker ports skip ufw<br/>(on the fix list below)" .-> Apps
    Server -- "upstream DNS, updates" --> Router
```

## The Ansible roles

| Role | What it does |
|---|---|
| `base` | Timezone, packages, zram swap, automatic security updates |
| `power` | Stops the laptop from sleeping when the lid closes, keeps the Ethernet chip awake, and runs a watchdog that resets the link if the router stops answering. Sends a Telegram alert when the charger disconnects, with reminders as the battery drains |
| `security` | Key-only SSH, fail2ban, and a `ufw` firewall that allows the LAN and Tailscale and denies everything else |
| `storage` | The NVMe data drive: fstab entry by UUID with `nofail`, USB power rule, folder layout, a weekly AdGuard config backup and a nightly backup of the HDD's configs onto it, plus Telegram alerts if the drive goes missing, backups stop, Minecraft is down or either drive's SMART health looks bad. It never partitions or formats a disk |
| `docker` | Docker CE from Docker's own repo, taking over the existing install. Its log rotation only reaches containers created afterwards, so each app role recreates an older container once |
| `maps` | The offline map, deployed from a templated Compose file |
| `home_assistant` | Home Assistant in Docker with host networking, so the firewall still sees its traffic |
| `kiwix` | Offline Wikipedia and iFixit. Stops before deploying if a ZIM is missing or a download is unfinished, since one broken file crashes the whole library |
| `minecraft` | Paper with the version pinned (a surprise upgrade once broke the world's datapack) and daily backups to the NVMe over RCON, password from the vault. Stops if the world folder is missing instead of generating a new one |
| `netprobe` | Pings the router and two outside hosts every 5 seconds and logs each change to the journal, so every outage gets a cause: the laptop's Ethernet link, the router, or the ISP |
| `logging` | Alloy ships the systemd journal and all container logs to Loki, with Grafana on top. Memory-capped, stored on the NVMe, and only reachable over Tailscale. A "Network drops" dashboard and a Telegram alert sit on top of `netprobe` |
| `ollama` | Runs small language models on the CPU for the [offline assistant](docs/roadmap.md#offline-ai-assistant) I'm building. Memory-capped, last in line for the CPU, and only reachable from the server itself. Comes with a [speed test](docs/ollama.md) for choosing a model |
| `assistant` | A web page that answers repair questions from the offline iFixit library, using the model in Ollama, with links to the source pages. Read-only container, memory-capped, and only reachable over Tailscale. Setup is in [docs/assistant.md](docs/assistant.md) |
| `backups` | Encrypted restic backups every night, to the NVMe and off-site to Backblaze B2, with weekly pruning and verification. Setup and restore steps are in [docs/backups.md](docs/backups.md) |
| `heartbeat` | Pings a service outside the house every 5 minutes while AdGuard answers DNS, so I also hear about it when the server itself is down. Setup is in [docs/heartbeat.md](docs/heartbeat.md) |

Machine-specific values like the interface name and IPs live in `inventory/host_vars`, and secrets live in an encrypted `group_vars/all/vault.yml`.

## How I avoid breaking the house

- I dry-run every change with `--check --diff` and read the diff before applying it.
- A role isn't finished until running it a second time changes nothing.
- CI runs `ansible-lint` (production profile), a syntax check and `gitleaks` on every push.
- New SSH config is checked with `sshd -t` before it's installed, and I keep a second session open while I test it.
- If the server dies, I turn DHCP back on in the ISP router, and the house is back online while I fix things.

I don't have a test VM. VirtualBox kept hanging on Windows 11 Home, so for now low-risk roles get dry runs on the real server. The network and AdGuard roles will wait until I have a proper test target.

## Things I learned the hard way

- **Check what's actually running.** When I wrote the `power` role, I found that half the fixes I thought I had weren't there. The watchdog's cron line was missing its user field, so it had never run once.
- **Cron's `PATH` is tiny.** `ethtool` lives in `/usr/sbin`, which cron can't see. The cron file now sets a full `PATH`.
- **NetworkManager will rewrite `resolv.conf`.** It did once and took down DNS for the whole house. Now it's told to leave DNS alone.
- **A laptop isn't a server.** Closing the lid kills the Ethernet link, and I've had drops with the lid open where only reseating the cable helped. The kernel log shows a clean loss of signal with no driver errors, which points at a worn Ethernet jack. A USB Ethernet adapter is probably the real fix.
- **Pin the versions of things you care about.** Minecraft was on `LATEST`, auto-upgraded, broke a world-generation datapack, and crash-looped for four days before anyone noticed. I wrote it up as a [short postmortem](docs/incidents/2026-10-minecraft-crash-loop.md).
- **Docker skips `ufw`.** Published container ports bypass the firewall entirely. Home Assistant uses host networking, so `ufw` applies to it. The other containers are next on the list.
- **Don't edit the repo with `sudo`.** A variables file ended up owned by root, and every later edit failed until I changed it back.

## Running it

Ansible runs from WSL2 Ubuntu on my Windows laptop and connects over SSH with a key.

```
pipx install --include-deps ansible && pipx install ansible-lint
ansible-galaxy collection install -r collections/requirements.yml

ansible-lint
ansible-playbook site.yml --check --diff --ask-vault-pass -K   # dry run
ansible-playbook site.yml --diff --ask-vault-pass -K           # apply
```
