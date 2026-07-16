# ISAO

Industrial Screen-Aware Operator Assistant is currently in **Phase 0: vision
viability testing**. Phase 1 work is intentionally gated until evaluation on
owner-supplied HMI screenshots passes the documented accuracy thresholds.

## Run the vision evaluation

1. Install Python 3.11+ and the project dependency: `python -m pip install -e .`
2. Place screenshots in `eval/screenshots/` and a matching JSON ground-truth
   file in `eval/ground_truth/`. See `eval/ground_truth/README.md`.
3. For an Ollama model, install and start Ollama, then pull the model, for
   example: `ollama pull qwen2.5-vl:7b`.
4. Run one backend at a time:

   ```bash
   python eval/vision_eval.py --backend ollama --model qwen2.5-vl:7b
   python eval/vision_eval.py --backend ollama --model llama3.2-vision:11b
   python eval/vision_eval.py --backend ollama --model minicpm-v
   ANTHROPIC_API_KEY=... python eval/vision_eval.py --backend anthropic --model claude-sonnet-4-6
   ```

The harness writes one JSON object per screenshot to
`eval/results/<model-name>.jsonl` and regenerates `eval/results/summary.md`.
It never treats a model response as an equipment-control recommendation.

To score existing result files without calling a model, run:

```bash
python eval/vision_eval.py --summarize
```

## Phase 0 gate

Do not begin Phase 1 without real screenshots and ground truth. The decision is:

* **Offline-first continue:** a local model reaches at least 90% tag accuracy
  and under 2% hallucination rate.
* **Hybrid continue:** local models fail, but Claude reaches at least 95% tag
  accuracy.
* **Kill:** Claude is below 90% tag accuracy on readable screens.

See `STATUS.md` for the current owner-data blocker.
