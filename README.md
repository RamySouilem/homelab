# homelab

[![Lint](https://github.com/RamySouilem/homelab/actions/workflows/lint.yml/badge.svg)](https://github.com/RamySouilem/homelab/actions/workflows/lint.yml)
[![Secret scan](https://github.com/RamySouilem/homelab/actions/workflows/secret-scan.yml/badge.svg)](https://github.com/RamySouilem/homelab/actions/workflows/secret-scan.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Ansible code for my home server: an old ASUS laptop running Debian that handles DNS and DHCP for the whole house, plus a handful of self-hosted services.

I built the server by hand first. This repo is me turning that into code, so the machine can be rebuilt from a fresh Debian install with one command instead of from memory and old notes.

```
ansible-playbook site.yml --ask-vault-pass -K
```

## At a glance

| | |
|---|---|
| **What it is** | A real, in-use server that the whole household depends on for internet access, described as code |
| **Infrastructure as code** | Ansible roles that are idempotent (a second run changes nothing), with per-host variables and no hard-coded machine details |
| **Linux and networking** | Debian 13, systemd, `ufw` firewall with a LAN allow-list, fail2ban, key-only SSH, DNS and DHCP for the LAN, Tailscale VPN and exit node |
| **Containers** | Docker Compose services deployed from templates, with memory limits and a deliberate choice of host networking where the firewall needs to see the traffic |
| **Security** | Secrets encrypted with `ansible-vault`, CI secret scanning on every push, no ports open to the internet |
| **CI** | GitHub Actions runs `ansible-lint` (production profile), a playbook syntax check and `gitleaks` |
| **Operations** | Dry runs before every change, drift detection, a documented rollback for the network, and a write-up of real outages and what they taught me |

The most useful parts to read are [How I keep it from breaking the house](#how-i-keep-it-from-breaking-the-house) and [Things I learned the hard way](#things-i-learned-the-hard-way).

## The machine
 
| | |
|---|---|
| Hardware | ASUS X541U laptop, 2 cores / 4 threads, 8 GB RAM |
| Disks | 500 GB HDD (OS and services), 512 GB NVMe in a USB enclosure (backups and data) |
| OS | Debian 13 (trixie), no desktop, SSH only |
| Network | Static IP on the home LAN, Tailscale for remote access |
 
What runs on it:
 
- **AdGuard Home**: DNS and DHCP for every device in the house
- **Tailscale**: remote access from my phone and laptop, no ports open to the internet
- **Minecraft** (Paper) with daily backups, reachable from outside through a playit.gg tunnel
- **Kiwix**: offline Wikipedia and iFixit
- **An offline world map** (MapLibre and Protomaps, served by nginx)
- **Home Assistant**: a smart-home dashboard, currently driving a WiZ smart lamp entirely over the LAN (no vendor cloud in the loop)
- **Uptime Kuma**: monitoring, with alerts sent to a Telegram bot

Because this box hands out IP addresses and answers DNS for the household, a bad change takes everyone offline, not just the server. Most of the safety habits below come from that.
 
```mermaid
flowchart LR
    WSL["Control node<br/>WSL2 Ubuntu on my laptop"] -- "SSH, key only" --> S["Debian server"]
    GH["GitHub Actions"] -. "lint on every push" .- Repo["This repo"]
    WSL --- Repo
    S --> AG["AdGuard Home<br/>DNS + DHCP"]
    S --> TS["Tailscale"]
    S --> D["Docker Compose<br/>Minecraft, Kiwix, map"]
    S --> HA["Home Assistant<br/>Docker, host networking"]
    S --> UK["Uptime Kuma"]
    AG --> House["Every device in the house"]
    HA -- "local UDP" --> Lamp["WiZ smart lamp"]
```

### Network and trust boundaries

Nothing on the server is reachable from the internet. Remote access goes through Tailscale, and the only public service, Minecraft, is reached through an outbound playit.gg tunnel, so the router has no port forwards at all.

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

### Storage and backups

Two drives back each other up, so no backup ever lives on the same disk as the data it protects. Solid lines run today; dashed lines are planned (see the list below).

```mermaid
flowchart LR
    subgraph HDD["500 GB HDD (OS disk)"]
        OS["Debian and service configs"]
        MCW["Minecraft world"]
        Static["Kiwix library and map tiles<br/>re-downloadable, not backed up"]
        CloudCopy["Copy of cloud/"]
    end
    subgraph NVMe["512 GB NVMe over USB, /mnt/data"]
        MCB["backups/minecraft<br/>daily, 7 days kept"]
        CFG["backups/hdd and backups/adguard"]
        Cloud["cloud/ (future)"]
    end
    Offsite[("Off-site, restic<br/>encrypted")]

    MCW -- "daily, via RCON" --> MCB
    OS -.->|"nightly (planned)"| CFG
    Cloud -. "nightly" .-> CloudCopy
    NVMe -. "planned" .-> Offsite
```
 
## What Ansible manages so far
 
| Role | What it does | Status |
|---|---|---|
| `base` | Timezone, base packages, zram compressed swap (zstd, 50%), automatic security updates | Applied, idempotent |
| `power` | Masks sleep and suspend, ignores the lid switch, keeps the Ethernet chip out of power saving, sets kernel arguments (`pcie_aspm=off`), installs an Ethernet watchdog | Applied, idempotent |
| `security` | SSH keys only (no passwords, no root login), fail2ban for SSH that never bans the LAN or Tailscale ranges, `ufw` firewall (default deny, LAN allow-list, DHCP, Tailscale and exit-node routing, Home Assistant's port and the lamp's push updates), unused Samba turned off | Applied |
| `docker` | Docker CE and the Compose plugin from Docker's official apt repository, adopting the existing install rather than reinstalling it | Applied, idempotent |
| `maps` | The offline world map: templated Compose file (kept in CasaOS's format so its dashboard tile still works), a check that the map data exists before deploying, and the container managed with `docker_compose_v2` | Applied, idempotent |
| `home_assistant` | Home Assistant in Docker with host networking and a 1 GB memory limit: creates its folders, templates the Compose file, starts the container. Home Assistant's own configuration (dashboards, devices) stays its own state, so Ansible and the web UI never fight over the same files | Applied |
| `logging` | Central logs: Grafana Alloy collects the systemd journal and every Docker container's output into Loki (30-day retention, data on the NVMe), with Grafana on top and two dashboards provisioned from the repo (a health overview and a log explorer). Memory-capped (about 930 MB ceiling in total, ~600 MB in real use), no ports on the LAN; Grafana is reachable only over Tailscale through `tailscale serve`. Refuses to deploy if the NVMe isn't mounted | New |
 
### What the Ansible setup is still missing
 
Roughly in the order I plan to tackle it:
 
- [ ] **Docker port exposure**: Docker-published ports bypass `ufw`, so each container's ports need binding to the right address (for example, `127.0.0.1` behind `tailscale serve` for services that should only be reachable over Tailscale). Home Assistant is the exception: it uses host networking, so `ufw` already filters it.
- [ ] **`storage` role**: the NVMe data drive's fstab entry (by UUID, with `nofail` so a missing drive never blocks boot), the USB power rule for the enclosure, the folder layout, and SMART monitoring tools. This role must never partition or format a disk.
- [ ] **Backup jobs**: a weekly copy of the AdGuard config and a nightly copy of the important HDD files (Compose files, `.env` files, system config, Home Assistant's config) onto the NVMe, so backups always live on a different drive from the data they protect.
- [ ] **Monitoring gaps**: an alert when the data drive isn't mounted (otherwise backups would quietly write to the wrong disk) and an alert when Minecraft is down or its backups stop.
- [ ] **One role per remaining Compose app** (Kiwix, Minecraft), with the app configs templated and their secrets coming from the vault. CasaOS stays as my dashboard for an overview of the machine; the apps it installed itself stay under its control, and Ansible manages the ones I run with my own Compose files.
- [ ] **`network`, `adguard`, `tailscale`, `playit`**: the risky ones, since a mistake here takes the house offline. These wait until I have a proper test target, probably container-based.
- [ ] **Off-server backups with restic**, encrypted and deduplicated, with failure alerts. Two drives in the same laptop protect against a dead disk, not against theft, fire or a power surge.
- [ ] **A full rebuild drill**: a blank machine becoming a working copy of the server, timed and written up here.
- [ ] Smaller cleanups: remove the desktop packages that came with the install, pin Home Assistant's image to a version instead of `stable`, and move the Docker repository task from the deprecated `apt_repository` module to `deb822_repository`.
## Other projects on this server
 
These run on the same box, and each one will get its own Ansible role once it exists.
 
### Offline AI assistant (RAG over the Kiwix library)
 
A chatbot I can open from my phone over Tailscale that answers questions from the offline library already on the server (iFixit repair guides first, then Wikipedia), with links back to the source pages on Kiwix. It runs fully offline: a small local model served by Ollama, a LanceDB vector index, and hybrid retrieval that combines keyword search (Kiwix's built-in full-text index) with vector search, merged with reciprocal rank fusion.
 
The interesting part is the constraint. Two CPU cores and 8 GB of RAM, shared with everything else, means a 1–3B parameter model, answers in tens of seconds, and indexing all of Wikipedia being a weeks-long job rather than an afternoon. So the plan is to start small (iFixit only), build a hand-labeled evaluation set, measure retrieval quality per method (keyword vs. vector vs. hybrid), and only expand once the numbers say it works. The orchestration API will be FastAPI in Python, and the frontend a React and TypeScript chat client with streamed, source-cited answers. CI will fail the build if retrieval quality drops below a threshold, a regression test for search quality.
 
### Personal cloud
 
Self-hosted files and photos on the NVMe drive, reachable from my devices over Tailscale and backed up nightly to the HDD, so the two drives keep backing each other up. I haven't picked the software yet. Nextcloud, Seafile, Immich (photos) and Syncthing are the candidates, and the deciding factor is what runs comfortably on 8 GB of RAM and a slow CPU next to everything else.
 
## Repo layout
 
```
.
├── ansible.cfg                  # points Ansible at the inventory and roles
├── site.yml                     # the playbook: applies every role in order
├── inventory/
│   ├── hosts.yml                # the server
│   └── host_vars/debian.yml     # per-machine values: interface name, IPs
├── group_vars/all/
│   ├── vars.yml                 # shared values: ports, paths, device IPs
│   └── vault.yml                # secrets, encrypted with ansible-vault
├── roles/
│   ├── base/
│   ├── power/
│   ├── security/
│   ├── docker/
│   ├── maps/
│   ├── home_assistant/
│   └── logging/
├── collections/requirements.yml # Ansible collections the roles depend on
└── .github/workflows/           # CI: lint.yml, secret-scan.yml
```
 
Anything that differs between machines, such as the network interface name or IP addresses, lives in `host_vars`, never inside a role. The real server's interface is `enp2s0f2`, and a test machine's won't be, so hard-coding it would break the first rebuild.
 
## Running it
 
Ansible runs from WSL2 Ubuntu on my Windows laptop (Ansible doesn't run natively on Windows) and connects to the server over SSH with a key.
 
One-time setup on the control node:
 
```
pipx install --include-deps ansible
pipx install ansible-lint
ansible-galaxy collection install -r collections/requirements.yml
```
 
Then, from inside the repo:
 
```
ansible-lint                                                   # catch mistakes first
ansible-playbook site.yml --check --diff --ask-vault-pass -K   # dry run: show what would change
ansible-playbook site.yml --diff --ask-vault-pass -K           # apply it
```
 
`-K` asks for the sudo password on the server. `--ask-vault-pass` decrypts the secrets in memory for the run.
 
## How I keep it from breaking the house
 
- **Every change gets a dry run first.** `--check --diff` shows exactly which files would change and how, like reviewing a pull request before merging. I read the diff before every real run.
- **The second run must change nothing.** If running the playbook twice reports `changed=0` the second time, the role describes a state rather than a list of commands. Every applied role passes this check.
- **Drift shows up on its own.** Re-running the dry run after making changes by hand tells me whether I touched anything Ansible owns.
- **Secrets never sit in Git in plain text.** `vault.yml` is committed encrypted. The vault password lives in my password manager, not in the repo.
- **CI checks every push.** GitHub Actions runs `ansible-lint` (production profile), a syntax check and a `gitleaks` scan of the full history for anything that looks like a secret. It needs no secrets of its own and never touches the server.
- **SSH changes are validated before they're installed.** The SSH config is checked with `sshd -t` before it replaces anything, and I keep a second SSH session open while testing a new login, in case I need to undo it.
- **There's always a rollback for the network.** If the server goes down, turning DHCP back on in the ISP router brings the house back online while I fix things.

Every change follows the same path:

```mermaid
flowchart LR
    Edit["Edit a role"] --> Lint["ansible-lint<br/>locally"]
    Lint --> Push["Push"]
    Push --> CI["CI: lint, syntax check,<br/>secret scan"]
    CI --> Dry["Dry run on the server<br/>--check --diff"]
    Dry --> Read{"Diff looks<br/>right?"}
    Read -- "no" --> Edit
    Read -- "yes" --> Apply["Apply"]
    Apply --> Again["Run again:<br/>changed=0?"]
    Again -- "no" --> Edit
```

I don't have a test VM yet. VirtualBox installs kept hanging on my Windows 11 Home laptop, where it has to run on top of WSL2's hypervisor. For low-risk roles, dry runs on the live server are a reasonable substitute. For the network and AdGuard roles they aren't, and those wait until I have a container-based test target.
 
## Things I learned the hard way
 
- **Check what's actually running.** Before writing the `power` role, I audited the server and found that half the fixes I thought were in place weren't. A udev rule had never been created, and the Ethernet watchdog's cron line was missing its user field, so it had never run once. Writing the role forced me to look.
- **Cron's `PATH` is tiny.** Jobs run with `/usr/bin:/bin`, so tools in `/usr/sbin` like `ethtool` aren't found. Ad-hoc Ansible commands hit the same thing as a normal user. The watchdog's cron file now sets a full `PATH`.
- **NetworkManager will rewrite `resolv.conf`.** It did once and took down DNS for the whole house. It's now told to leave DNS alone, and the file is locked.
- **AdGuard can't do DHCP from a normal Docker container.** It runs natively under systemd instead.
- **A laptop isn't built to be a server.** Closing the lid kills the Ethernet link. The kernel log during one outage showed a clean loss of signal with no driver errors, and only reseating the plug fixed it, which points at the laptop's Ethernet jack. The lid stays open, and a USB Ethernet adapter is the likely long-term fix.
- **Pin versions of things that matter.** Minecraft was set to `LATEST`, auto-upgraded, broke a world-generation datapack, and crash-looped for four days before anyone noticed. It's pinned now, and "alert when it's down" is on the list.
- **Host networking puts a container back behind the firewall.** Normal Docker port publishing bypasses `ufw`, but Home Assistant runs with host networking, so `ufw` filters it like a native service. Its web port had to be added to the LAN allow-list, and the WiZ lamp pushes its state changes back to the server on a separate UDP port (38900, found with `ss -ulpn` on the running container rather than guessed), which gets its own rule that only accepts traffic from the lamp's IP.
- **A dry run can't fully test a brand-new app.** In check mode Ansible doesn't create the app's folder, so the Compose task that points at it fails. That error is expected the first time; the real run creates the folder first. Dry runs also always report one Docker task as changed (a quirk of `get_url` in check mode), which I confirmed by checking the file on the server instead of trusting the report.
- **Don't edit the repo with `sudo`.** A shared variables file created with `sudo` ended up owned by root, and later edits failed with "Permission denied" until I gave it back to my user.
