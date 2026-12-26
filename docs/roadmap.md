# Roadmap

What's still done by hand, and what I'm planning next, roughly in order.

## Still to move into Ansible

- [ ] **Lock down Docker ports.** Published container ports skip `ufw`, so each one needs binding to the right address, for example `127.0.0.1` behind `tailscale serve` for anything that should be Tailscale-only.
- [x] **A `storage` role** for the NVMe: the fstab entry (by UUID, with `nofail` so a missing drive never blocks boot), the USB power rule, the folder layout and SMART monitoring. It never partitions or formats a disk.
- [x] **Backups to the other drive.** A weekly copy of the AdGuard config and a nightly copy of the important HDD files onto the NVMe.
- [x] **Alerts I was missing:** when Minecraft is down, when the OS disk's SMART health looks bad, and when the whole server is down. The last one needs a service outside the house, see [heartbeat.md](heartbeat.md).
- [x] **Roles for Kiwix and Minecraft**, with their secrets coming from the vault.
- [ ] **`network`, `adguard`, `tailscale` and `playit`.** These are the risky ones, so they wait for a proper test target.
- [x] **Off-site backups with restic.** Two drives in one laptop don't help against theft or fire, so configs and the Minecraft world also go to Backblaze B2, encrypted. See [backups.md](backups.md).
- [ ] **A full rebuild drill:** a blank machine turned into a working copy of the server, timed and written up.
- [ ] Cleanups: remove the desktop packages and pin Home Assistant's image.

## Storage and backups

The two drives back each other up, so a backup never sits on the same disk as the data it protects. Solid lines already run. Dashed lines are planned.

```mermaid
flowchart LR
    subgraph HDD["500 GB HDD (OS disk)"]
        OS["Debian and service configs"]
        MCW["Minecraft world"]
        Static["iFixit library and map tiles<br/>re-downloadable, not backed up"]
        CloudCopy["Copy of cloud/"]
    end
    subgraph NVMe["512 GB NVMe over USB, /mnt/data"]
        MCB["backups/minecraft<br/>daily, 7 days kept"]
        CFG["backups/hdd and backups/adguard"]
        Wiki["Wikipedia<br/>re-downloadable, not backed up"]
        Cloud["cloud/ (future)"]
    end
    Offsite[("Backblaze B2, restic<br/>encrypted")]

    MCW -- "daily, via RCON" --> MCB
    OS -- "nightly" --> CFG
    Cloud -. "nightly" .-> CloudCopy
    CFG -- "nightly" --> Offsite
    MCB -- "nightly" --> Offsite
```

## Other projects for this box

### Offline AI assistant

A chatbot I can open from my phone that answers questions from the offline library already on the server (iFixit first, then Wikipedia) and links back to the source pages. It uses a small local model in Ollama, a LanceDB index, and hybrid keyword and vector search.

The hard part is the hardware. With 2 cores and 8 GB of RAM shared with everything else, I'm limited to a 1–3B model, answers take tens of seconds, and indexing all of Wikipedia takes weeks. So I'll start with iFixit only, build a small hand-labelled test set, and measure keyword vs. vector vs. hybrid retrieval before going any bigger. CI will fail if retrieval quality drops.

### Personal cloud

Files and photos on the NVMe, reachable over Tailscale and backed up to the HDD. I'm choosing between Nextcloud, Seafile, Immich and Syncthing, and the deciding factor is what runs comfortably next to everything else on 8 GB.
