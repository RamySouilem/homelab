# Dot, the offline assistant

The `assistant` role runs Dot, a web page at `http://debian:8100/`, reachable over Tailscale only. It answers repair questions from the offline iFixit library and other questions from the offline Wikipedia, with links to the pages it used. The code is in its own repo, `offline-assistant`.

It needs four things on the server first. The role stops with a message if one of the last three is missing.

1. The language model, in Ollama:

   ```
   sudo docker exec ollama ollama pull qwen3.5:2b-q4_K_M
   ```

2. A copy of the `offline-assistant` repo in `~/offline-assistant`. The image is built from it.
3. The search index in `/mnt/data/rag`. Building it takes about 6.5 hours for iFixit. The steps are in the README of that repo.
4. The Wikipedia file that Kiwix uses, in `/mnt/data/kiwix`. It's on the NVMe because Dot reads many small pieces of it for every answer, which is slow on the hard disk. Dot searches it with the index inside the file, so there's nothing to build. After a new download, change `wikipedia_zim` in `group_vars/all/vars.yml`.

## Updating it

Copy the new code to `~/offline-assistant` on the server and run the playbook again. It rebuilds the image and restarts the container.

## Ratings

The 👍 and 👎 under an answer are saved in `~/assistant/ratings/ratings.jsonl`, with the question and the answer. The file survives rebuilds and is in the nightly backup. To turn the ratings into test questions for the search:

```
sudo docker exec assistant python -m assistant.ratings /ratings/ratings.jsonl > ~/my-questions.jsonl
```

Good answers go into the new file. The ones whose right page isn't known, such as every 👎, are listed on the screen instead.

The questions are private, so don't commit that file to a public repo.

## If something is wrong

If the NVMe drops out and comes back, restart the containers that read Wikipedia from it: `sudo docker restart kiwix assistant`. Until then, Kiwix only has iFixit.

```
sudo docker logs --tail 50 assistant
sudo docker stats --no-stream assistant ollama
```

It uses about 700 MB of memory all the time, and Ollama adds about 1.6 GB while it answers and for 5 minutes after. If the server runs out of memory, both are stopped before AdGuard and Minecraft. To free the memory, run `sudo docker stop assistant`.
