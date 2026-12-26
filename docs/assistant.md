# Dot, the offline assistant

The `assistant` role runs Dot, a web page at `http://debian:8100/`, reachable over Tailscale only. It answers repair questions from the offline iFixit library, with links to the pages it used. The code is in its own repo, `offline-assistant`.

It needs three things on the server first. The role stops with a message if one of the last two is missing.

1. The language model, in Ollama:

   ```
   sudo docker exec ollama ollama pull qwen3.5:2b-q4_K_M
   ```

2. A copy of the `offline-assistant` repo in `~/offline-assistant`. The image is built from it.
3. The search index in `/mnt/data/rag`. Building it takes about 6.5 hours for iFixit. The steps are in the README of that repo.

## Updating it

Copy the new code to `~/offline-assistant` on the server and run the playbook again. It rebuilds the image and restarts the container.

## If something is wrong

```
sudo docker logs --tail 50 assistant
sudo docker stats --no-stream assistant ollama
```

It uses about 700 MB of memory all the time, and Ollama adds about 1.6 GB while it answers and for 5 minutes after. If the server runs out of memory, both are stopped before AdGuard and Minecraft. To free the memory, run `sudo docker stop assistant`.
