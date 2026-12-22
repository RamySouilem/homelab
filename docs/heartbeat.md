# Outside heartbeat

Every alert on this server is sent by the server, so none of them can report that it's off. The `heartbeat` role pings an outside service every 5 minutes, but only while AdGuard is answering DNS queries. When the pings stop, that service sends the alert.

It covers a dead battery, a crash, a dropped Ethernet link, an internet outage and AdGuard being down. The alert can't tell you which one. The "Network drops" dashboard can, once the server is back.

## Setup

1. Create a free account on [healthchecks.io](https://healthchecks.io) and add a check with a **period of 5 minutes** and a **grace time of 10 minutes**. Short blips and reboots then stay quiet.
2. Connect [Telegram](https://healthchecks.io/integrations/telegram) under Integrations, and make sure it's switched on for the check. Keep email on as well.
3. Give the check a name, such as `homelab`. The status badge in the README is public, and on an unnamed check it shows the ping ID.
4. Copy the check's ping URL. Treat it as a secret, since anyone who has it can fake a ping.
5. Run `ansible-vault edit group_vars/all/vault.yml` and add:

   ```yaml
   vault_heartbeat_url: "https://hc-ping.com/..."
   ```

6. Run the playbook. The check should turn green within a few minutes.

To test the alert, run `sudo systemctl stop heartbeat.timer`, wait 15 minutes for the message, then start the timer again.

If the house itself is offline, your phone needs mobile data to receive the alert.
