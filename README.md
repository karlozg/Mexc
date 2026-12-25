# MEXC X2

Experimental cloud **paper trading** with MEXC public market data and optional DeepSeek analysis. Starts with 1,000 virtual USDT. **Never places real orders.**

## First run
1. Revoke the DeepSeek API key previously pasted into chat. Generate a replacement.
2. Open **Settings → Secrets and variables → Actions → New repository secret**. Set name `DEEPSEEK_API_KEY` and paste the replacement key there, never in code.
3. Open **Actions → MEXC X2 paper engine → Run workflow** to launch a manual run. GitHub may delay scheduled 10-minute runs.
4. Results will be committed to `data/state.json`, `data/history.json` and `dashboard/index.html`. Download the HTML to view it; it is not automatically hosted.

## Current prototype
- Tracks 10 candidate USDT pairs, filters by reported 24-hour volume.
- Uses price momentum and optional DeepSeek analysis of a current market snapshot.
- Applies 0.1% simulated fees plus 0.1% simulated slippage per side.
- Preserves state and decisions across runs via repository commits.
- Does not use real MEXC account keys or place orders.

## Important limits
This is a **first experimental implementation**, not a proven profitable strategy or a full causal research platform. DeepSeek is not browsing news; it only sees the supplied MEXC market data. Astra cannot be called using a ChatGPT subscription from GitHub Actions. A public repository reveals virtual trading activity but must never contain secrets. Future work: backtests, causal event feeds, error attribution, risk limits, review reports, and tests.
