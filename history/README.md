# Taiwan stock daily history

`data/<code>.json` contains ascending `[YYYY-MM-DD, open, high, low, close, volume]` rows. The date is the **Taiwan trade date**, price is in TWD (as reported, not dividend-adjusted), and volume is shares, not lots. No bars are copied from the dashboard or generated for holidays, suspensions, or before data begins.

`manifest.json` identifies the requested inclusive window (`start` to `asOf`), latest actual observation (`latest`), and actual `first`, `last`, and `count` for every code. Source: [FinMind TaiwanStockPrice](https://api.finmindtrade.com/api/v4/data) (`dataset`, `data_id`, `start_date`, `end_date`). For listed/OTC symbols, price fields are `open`, `max`, `min`, `close`; volume is `Trading_Volume`. Prices and volume are kept as returned, without rounding or split adjustments by this tool.

For current emerging-market stocks, FinMind’s `open` can be the **previous session’s average price**, even when it falls inside today’s high–low range. The refresh instead requests [Cnyes daily bars](https://ws.api.cnyes.com/ws/api/v1/charting/history) using the emerging venue (`TWG:<code>:STOCK`). It uses the reported open only when the same date’s high, low, close and positive share volume agree exactly with FinMind; otherwise the date is recorded in `omitted`. For [4980 佐臻](https://www.cnyes.com/twstock/4980), the 2026-12-04 open was 30.10, not the 30.03 previous average shown by [TPEx](https://www.tpex.org.tw/openapi/v1/tpex_esb_latest_statistics). The original FinMind/Cnyes-only snapshot started on 2019-03-18. The [full-window audit](audit/README.md) subsequently verified earlier trades, including 2016-12-06.

## Coverage and gaps

- Current market, ISIN, and `marketListed` come from TWSE’s [listed securities](https://isin.twse.com.tw/isin/C_public.jsp?strMode=2), [OTC securities](https://isin.twse.com.tw/isin/C_public.jsp?strMode=4), and [emerging securities](https://isin.twse.com.tw/isin/C_public.jsp?strMode=5) registers. The register date is **not** necessarily the first trade ever under a code. Some source series include earlier-market observations. Filter to `date >= marketListed` if only the current venue is wanted. We do not splice predecessors into holding-company histories.
- `omitted` gives source dates whose OHLC was incomplete or internally impossible (e.g. open above the reported high). No price replacement or interpolation. A source-reported zero volume is retained only with complete valid prices.
- `missingWithinCoverage` compares the symbol's first-to-last interval with the union of observed trading dates across the watchlist. This is a diagnostic, **not** an official exchange calendar or a claim about the cause of a gap. Dates outside that symbol’s observed interval are not counted.
- As of the initial 2026-12-01 Taipei fetch, every symbol's last source date was 2026-11-30. Of 108 symbols, 19 began after 2016-12-01; 16 had observations before their current-market listing date. For example 3711 began on its current listing date (2018-04-30); 7788 had source bars from 2024-11-04 before its current-market listing on 2025-10-16. Some early bars may represent emerging-market trading; avoid assuming uniform market microstructure. Dates and sample sizes should be taken from the manifest rather than assuming ten full years for every symbol.

## Refresh from repository root

```sh
python -m pip install requests
python -B history/refresh.py
python -B -m unittest discover -s history -v
```

The history is keyed by the stock codes in the union of the dashboard’s `const E` watchlist and `daily/wearables.json`. Each run requests a 14-calendar-day overlap before each last observation and replaces that tail, pruning rows older than ten calendar years from today in Taipei. The latest date is whatever the source returns on or before today; run after the market closes for end-of-day updates. Use `python -B history/refresh.py --full` to include older corrections. All downloads and the register check must succeed before publishing; files are individually replaced using temporary files, with the manifest written last. Do not run concurrent local writers. Tests are offline and cross-check row validity, daily order, membership, metadata, and recorded gaps against every stored file.

## Historical backfill (separate from rolling refresh)

See [the 124-stock audit and limitations](audit/README.md). To rebuild for the inclusive window already in `manifest.json` (not the current system date):

```sh
python -B history/backfill.py --cache ../wearable-backfill-cache
python -B -m unittest discover -s history -v
```

Use a new cache directory for live re-fetching. The cache is keyed by the precise source URL; `audit/queries.json` gives the SHA-256 of each raw response. Do not run a refresh or another audit concurrently. Previously recovered rows are revalidated against the original baseline on audit replay; a disagreement aborts publication rather than silently overwriting a verified row. `refresh.py` retains audited bars inside its rolling window, including on `--full`. Its manifest reference is dated: rerun the separate audit to bring the gap report up to date. The historical audit is not a review of every *existing* opening value in earlier emerging-market portions of subsequently listed stocks.
