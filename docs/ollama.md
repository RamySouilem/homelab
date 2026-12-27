# Choosing a model for the offline assistant

The `ollama` role installs [Ollama](https://ollama.com), which runs language models on the server itself. The role doesn't download any models. A speed test does that, and shows which model is fast and accurate enough on a 2-core laptop with no GPU.

## What the test does

`bench.py` asks every model the same five questions. Each one comes with four short passages to answer from, which is how the finished assistant will work. One question is in French, and one can't be answered from the passages, to see if the model admits it.

It measures:

- **Reads:** how fast the model gets through the passages. On a slow CPU, this is most of the wait before the first word.
- **Writes:** how fast the answer appears.
- **First word** and **full answer:** the wait, in seconds.
- **Right passage cited:** whether the answer points to the passage that holds it.

The numbers only settle the speed. The answers are saved next to the script in a Markdown file, to judge by eye.

| Model | Download |
|---|---|
| `LiquidAI/lfm2.5-1.2b-instruct:q4_k_m` | 0.7 GB |
| `qwen3.5:0.8b-q8_0` | 1.0 GB |
| `qwen3.5:2b-q4_K_M` | 1.9 GB |
| `granite4.1:3b` | 2.1 GB |

## Running it

On the server, inside `tmux` so it survives a dropped connection:

```
cd ~/ollama
free -h
tmux new -s bench
./bench.py --pull
```

A model is skipped if loading it would leave the server short of memory. To make room, stop Minecraft with `cd ~/minecraft && sudo docker compose stop` and start it again afterwards.

Other options: `./bench.py --help`.

## Memory

The container may use 3 GB. The model takes most of that, and Ollama also remembers earlier prompts so it doesn't have to read them again. By default that memory can grow to 8 GB, whatever the container's limit is. In a test with the same limit, a few of Dot's questions in a row were enough to get Ollama killed. `ollama_prompt_cache_mb` in the [role's defaults](../roles/ollama/defaults/main.yml) keeps it to 256 MB.

To see if it was ever killed for this:

```
sudo journalctl -k --grep "Killed process"
```

## Everyday commands

```
sudo docker exec ollama ollama list        # downloaded models
sudo docker exec ollama ollama ps          # models in memory now
sudo docker exec ollama ollama rm <model>  # delete one
```

Models are in `/mnt/data/ollama`. They aren't backed up, because they can be downloaded again.
