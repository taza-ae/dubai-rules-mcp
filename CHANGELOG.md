# Changes

## 0.1.0

First version.

- Nineteen read-only tools over eight tables: rules, purchase and mortgage, the seven emirates, rent, move-in
  costs, cheques, running costs, tolls and parking, the glossary, Makani numbers and addresses.
- Every answer carries the rule, its official source, the date checked, the table version and a credit line.
- A firm `found: false` answer for prices, rents, yields and anything else outside the tables.
- stdio transport; current protocol revision and the older handshake.
- Tables bundled at pinned commits, rebuilt by `tools/sync_upstream.py`.
