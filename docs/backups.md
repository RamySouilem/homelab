# Backups

| Copy | Where | Made by |
|---|---|---|
| Live data | HDD | |
| Nightly config copy, daily Minecraft world | NVMe, `/mnt/data/backups` | `storage` role, mc-backup |
| Local restic repository | NVMe, `/mnt/data/restic` | `backups` role |
| Off-site restic repository | Backblaze B2 | `backups` role |

restic runs at 05:00, after the other two. It encrypts everything before it leaves the server and only uploads what changed. It keeps 7 daily, 4 weekly and 6 monthly snapshots, and once a week it prunes the rest and verifies the repository. Kiwix ZIMs and map tiles aren't included, because they can be downloaded again.

`storage-check` sends a Telegram alert when a repository has had no fully successful run for 26 hours, and another when it's fixed.

## Setup

1. Create a [Backblaze B2](https://www.backblaze.com/sign-up/cloud-storage-v2) account. Pick the EU Central region: it can't be changed later.
2. Create a **private** bucket. Set its Lifecycle Settings to **Keep only the last version of the file**, otherwise pruned data stays in the bucket and counts towards the bill.
3. Add an application key limited to that bucket, with **Read and Write** access and **Allow List All Bucket Names** ticked. The secret is shown once. The master key won't work, because B2's S3 API doesn't accept it.
4. Generate the repository password with `openssl rand -base64 32`.
5. Save the password, the key and the bucket's address in a password manager. **Without the password the backups can't be read by anyone.** If the only copy is on the server or in the vault, a fire could take it along with everything else.
6. Run `ansible-vault edit group_vars/all/vault.yml` and add:

   ```yaml
   vault_restic_password: "..."
   vault_restic_offsite_repo: "s3:https://<bucket endpoint>/<bucket name>"
   vault_restic_offsite_key_id: "..."
   vault_restic_offsite_secret: "..."
   ```

   The endpoint is on the bucket's page, for example `s3.eu-central-003.backblazeb2.com`.
7. Run the playbook, then start the first backup by hand:

   ```
   sudo systemctl start --no-block restic-backup
   sudo journalctl -fu restic-backup
   ```

Leaving out the three `offsite` values sets up only the local repository. Leaving out the password skips the role.

## Restoring

`restic-repo` runs restic with the right settings. Use `local` for speed, or `offsite` if the drive is gone.

```
sudo restic-repo offsite snapshots

# Configs, into a separate folder. Copy back what you need from there.
sudo restic-repo offsite restore latest --tag configs --target /mnt/data/restore

# Minecraft world, as a tar file. Stop the server before unpacking it into ~/minecraft/data.
sudo restic-repo offsite dump --tag minecraft latest /minecraft-world.tar > /mnt/data/world.tar
```

If the server itself is gone, any machine with restic can read the off-site copy. Set `RESTIC_REPOSITORY`, `RESTIC_PASSWORD`, `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` from the password manager and use plain `restic`.
