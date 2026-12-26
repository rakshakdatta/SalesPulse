# Data notes

Source: Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C5CG6D. Licence: CC BY 4.0.

A UK online gift retailer, 1 December 2009 to 9 December 2011, 1,067,371 raw rows in two sheets.

## Cleaning rules

| Finding | Rule | Why | Rows |
|---|---|---|---|
| Both sheets contain 1-9 December 2010 | Keep the later sheet's copy | Otherwise those days count twice | 22,523 dropped before loading |
| Identical rows | Reject as `duplicate_row` | Treated as export repeats. Some could be a real second scan | 11,812 |
| Price zero or negative | Reject as `non_positive_price` | Stock write-offs and corrections, not sales | 5,986 |
| Postage, fees, manual entries, test codes | Reject as `non_product_code` | Not product sales | 5,694 |
| Invoice numbers starting `A` | Reject as `invalid_invoice` | Bad-debt adjustments | 6 |
| Invoices starting `C` (cancellations) | **Keep**, flagged `is_cancellation` | Net revenue must subtract them | kept |
| Missing customer ID | **Keep** | The sale happened; customer IDs are not used in reporting | kept |

Accepted 1,021,350 rows and rejected 23,498. With the 22,523 overlap rows this accounts for all 1,067,371.
A row failing several rules is counted once, under the first.

## Days with no sales

The shop almost never trades on Saturdays and closes around Christmas and UK bank holidays.
These days are kept as zeros so weekday comparisons and forecasts line up.

## Metrics

| Metric | Definition |
|---|---|
| Revenue | quantity x price, **net** of cancellations |
| Gross revenue | the same, excluding cancellations |
| Orders | distinct invoices that are not cancellations |
| Units | net quantity |
| Average order value | gross revenue / orders |

Net revenue is used for anomalies and forecasts, so a huge order cancelled the same day does not look like a spike.

The last day, 9 December 2011, is only partly recorded and is left out of the forecast backtest.
