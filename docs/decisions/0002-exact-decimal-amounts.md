# Record 2: The amounts of the State budget and accounts are stored as exact decimals

## Context

The parsers read and sum the amounts of the sources as exact `Decimal` values. When these values
were stored as `float64`, *"the published value was not the value read"*: a read amount of
2824855.8 became 2824855.799999999813735485076904296875
([pull request 242](https://github.com/tryph0n/public-money-fr/pull/242)). The first publish was
the last moment to choose the type without a break for the readers of the datasets.

## Decision

The amounts in euros of the State budget and accounts are exact decimals with 2 decimals and 18
digits: the type `Decimal(18, 2)` in the schemas, and `decimal128(18, 2)` in the Parquet files. A
column that can hold several units, such as `value` in `macro_fr` (euros, per cent of GDP or per
cent), stays `float64`, also for its amounts in euros, because a rate can have more than 2
decimals ([issue 237](https://github.com/tryph0n/public-money-fr/issues/237)). Counts of staff and
rates stay `float64` too.

A table that copies amounts in euros from `macro_fr` has no such column: its `amount_eur` is a
`Decimal(18, 2)` like every other column of that name, because one name has one type in the
published tables. The table `state_negotiable_debt` does so
([issue 437](https://github.com/tryph0n/public-money-fr/issues/437)). It reads each `float64`
amount as the decimal that the float writes, and stops the build when that is not a whole number of
cents.

The conversion rounds nothing: it refuses an amount that does not fit. When a producer publishes
more than 2 decimals, the parser of that source rounds to the cent first, by a rule that the page
[Methods](../methods.md#parse) gives.

Integer cents were not chosen, because *"a reader who skips the column name can publish a figure
100 times too large"* ([issue 237](https://github.com/tryph0n/public-money-fr/issues/237)).

The schemas are in `core/tables/schemas.py`, the Parquet types in `core/tables/writer.py`, and the
conversion in `core/parse/numbers.py`. The section [Parse](../methods.md#parse) of the page Methods
says how a parser reads an amount.

## Status

Accepted. Made by [issue 237](https://github.com/tryph0n/public-money-fr/issues/237) and
[pull request 242](https://github.com/tryph0n/public-money-fr/pull/242).

## Consequences

- A decimal can be slow to read in pandas. `dtype_backend="pyarrow"` keeps the type
  ([issue 237](https://github.com/tryph0n/public-money-fr/issues/237)).
- An amount with more than 18 digits, or with more than 2 decimals from a source that has no
  rounding rule, stops the build. A person must then decide what to do for that source.
- The tables hold two kinds of number columns, and only the decimal type can keep the cents of
  every amount exact. A reader must read the type and the unit of each column.
