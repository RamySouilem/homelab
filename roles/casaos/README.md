# casaos

Copies the dashboard's tile icons into CasaOS's web folder, so they load without internet. CasaOS itself is installed by hand.

Each app's name, icon and link are in the `x-casaos` block at the end of its compose template. Changing that block doesn't restart the container.

AdGuard Home and Tailscale aren't containers, so their tiles are links kept in CasaOS's own settings. Set their icons once: hover over the tile, then ⋮ → Setting → Icon URL.

| Tile | Icon URL |
|---|---|
| AdGuard Home | `/homelab-icons/adguard-home.svg` |
| Tailscale | `/homelab-icons/tailscale.svg` |

Logos come from [Dashboard Icons](https://github.com/homarr-labs/dashboard-icons) (Apache-2.0), [Lobe Icons](https://github.com/lobehub/lobe-icons) (MIT) and [Fluent Emoji](https://github.com/microsoft/fluentui-emoji) (MIT), placed on a white tile. They belong to their projects.
