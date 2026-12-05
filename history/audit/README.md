# Full-window missing-bar audit · 2026-12-05 snapshot

**124 symbols checked; 2,663 daily bars added to 15 histories.** All 280,838 baseline rows were compared against the branch HEAD and left unchanged. The resulting 283,501 bars cover 2016-12-05 through the last observed session, 2026-12-04; the requested end was 2026-12-05. Sessions are the union of observed watchlist dates, not a claim that each company traded on each date.

| Baseline candidates | Added | Still absent |
|---|---:|---:|
| Before first available bar (16,459) | 474 | 15,985 |
| Within baseline coverage (4,891) | 2,189 | 2,702 |
| Trailing (0) | 0 | 0 |
| **Total (21,350)** | **2,663** | **18,687** |

Of those still absent, **634** have explicit no-trade evidence and **18,053** remain unknown or excluded. Of the unknowns, 17,203 have no dated record in the sources checked; that is not proof of a no-trade session or an IPO date. Another 692 lack a verified first trade at raw price/share scale, 134 have positive volume but no official regular-session OHLC, 17 have predecessor identity concerns, five have unresolved off-system volume scope, and two have conflicting zero/positive volume. Current ISIN registration dates are not lifetime listing boundaries.

Every symbol had a Yahoo full-window request. For the 43 symbols with candidate dates we also queried full-window FinMind records, bounded Cnyes chart ranges, and dated TWSE/TPEx reports. Venue fallbacks and MoneyDJ were used where relevant. The final ledger has **2,249 distinct URLs**, with no failed requests or decodes. Successful empty responses do not count as observations. 81 names had no candidates; 28 had candidates but gained no qualifying bar. The other 15 gained: `2645` +78, `4576` +17, `4770` +100, `4923` +288, `4980` +487, `5292` +457, `6526` +106, `6617` +212, `6658` +201, `6670` +30, `6742` +152, `6811` +181, `6913` +164, `7704` +89, `7788` +101.

## 4980 佐臻 · TW0004980008

The first verified bar moved from **2019-03-18 to 2016-12-06**. Of 622 baseline candidates, 445 precoverage and 42 internal bars were added. The history now contains 2,302 bars. The 2016-12-05 session was reported with zero volume. There are 132 no-trade dates and three unresolved dates:

- **2018-10-24:** on-system and off-system trades; left out rather than choosing a combined volume convention.
- **2019-12-16 and 2026-05-05:** conflicting opens/price paths; positive volume does not establish the first price.

On 2017-01-06 MoneyDJ reports open 24.10, high 24.10, low 23.90, close 24.00. The historical Cnyes payload corroborates those prices; TPEx and FinMind both report 15,000 shares. The 2026-12-02 bar is `[30.0,30.55,27.7,30.35,34672]`; the incomplete Cnyes candle alone would not establish it.

## Evidence and replay

- [stocks.csv](stocks.csv) / [stocks.json](stocks.json): per-name baseline and final coverage, candidate positions, outcomes, and query/error counts. [candidates.csv](candidates.csv): every candidate date and decision. [unresolved.json](unresolved.json): all dates intentionally left absent.
- [additions.json](additions.json): exact new bar, chart row, FinMind row, official record, nearby and recent overlap dates, and zero-based `queryIds` into [queries.json](queries.json). The ledger records the actual source URLs and raw-body SHA-256. `finmind` = `[open_or_reference,high,low,close,shares]`; an ESB `exchange` row = `[null,high,low,null,onSystemShares,offSystemShares,onSystemExecutionCount]`. The monthly report does not publish first/last trade. OTC monthly volume can be rounded lots and is not used as exact shares.
- Follow the [history README](../README.md) to fetch fresh or replay a cache. A cached rerun reproduced all 124 data files, manifest and six machine-readable audit artifacts byte-for-byte.

## Acceptance rules

No prior average or close is assigned to open, no adjusted series is converted back to raw, and no zero-volume bar is inserted. The chart must supply an opening field; official/FinMind prices and positive share volume, date, identity and venue, recent and gap-local overlaps constrain acceptance. Yahoo `adjclose` is never used; the ordinary quote fields can themselves be split-scaled and are rejected when they disagree with raw evidence. Cnyes TWS/TWG aliases are not independent sources. For older 4980 TWG payloads the fields often appear in `[low,first,high,last]` order: they corroborate MoneyDJ's explicit OHLC, not a guessed reordering used on its own. MoneyDJ volume is rounded lots and **never** determines the published shares. On odd-lot days the chart may show zero *whole lots*; the positive share count comes independently and exactly from TPEx and FinMind. On certain illiquid days a reported first/last pair can be proven using the official execution count and traded range (one price only, or exactly two executions at different extremes).

Sources: [TWSE daily reports](https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY), [TPEx ESB](https://www.tpex.org.tw/www/zh-tw/emerging/historical), [TPEx OTC](https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingStock), [FinMind](https://api.finmindtrade.com/api/v4/data), [Cnyes](https://ws.api.cnyes.com/ws/api/v1/charting/history), [MoneyDJ 4980](https://www.moneydj.com/z/BCD/czkc1.djbcd?a=ASR4980&b=D&c=9999), and Yahoo Finance (actual dated URLs in ledger). An exploratory FinMind tick request for 4980 on 2017-01-06 returned a subscription requirement. This audit does not re-certify legacy rows already present, particularly pre-transfer opens for companies now listed on other venues.
