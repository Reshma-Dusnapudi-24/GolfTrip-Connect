# Expense allocation and payment tracking

GolfTrip Connect never holds or moves money. Payments are made elsewhere and recorded here. All arithmetic is `Decimal`; balances are calculated on every read and never stored (`backend/app/modules/finance/ledger.py`).

## Eight split methods
| Method | Weight used |
|---|---|
| Equal | 1 for each confirmed golfer without an exemption |
| Selected | 1 for each chosen golfer |
| Exact | The entered amounts, which must add up to the cost |
| Percentage | Entered percentages, which must add up to 100 |
| Shares | Entered weights |
| Room type | A weight for each room type, taken from room assignments |
| Nights | Nights from room assignments |
| Rounds | Golf rounds in the plan that include the golfer |

**Rounding.** Shares are cut to whole cents. Spare cents go one at a time to the largest remainder, ties broken by golfer ID, so the parts always add up to the cost exactly.

**Deposits** are part of each share, not an extra charge. The share is divided into deposit and balance in proportion to the booking's deposit.

## Worked example, from the demo (12 golfers, $12,000)
| Cost | Total | Method | Each |
|---|---|---|---|
| Lodging | $6,000 | Room type, weights 4 shared and 7 single | 8 sharing pay $400, 4 singles pay $700 |
| Golf | $3,600 | Selected, 10 golfers | $360 |
| Transport | $1,200 | Selected, 8 golfers | $150 |
| Dinner | $1,200 | Equal, 12 golfers | $100 |

## Changing what people owe
The organizer previews the change, receives an `effect_id`, and can approve only that exact preview with a reason. Nothing is reallocated on its own.

## Payments
Submitted, then confirmed or rejected by the recipient or a finance manager; either side can dispute, and both statements are kept. Only confirmed payments count. A confirmed record is corrected by an opposite record. Nobody approves their own payment while another person could. A repeat of the same request ID records nothing new.

## Status precedence
Disputed, refunded, waived, paid, overdue, partially paid, due (within 14 days), otherwise confirmed; estimated costs stay estimated. Each change stores actor, time, reason and reference.

## Adjustments, exposure and closing
Waiver, subsidy, sponsorship, loyalty offset, cancellation credit and refund are separate entries; the original charge stays. Exposed is booked cost golfers have not covered; fronted is vendor payments beyond collections. A trip closes only when it is completed, no claim is open and the unexplained difference is within the tolerance (default $1.00).
