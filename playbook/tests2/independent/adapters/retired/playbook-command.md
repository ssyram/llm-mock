# Retired combined compile/replay adapter

Raw request replay now invokes the frozen `mock2.mjs` entry directly. Compile-only normalized IR observations remain separately gated by `compile-observation-command.mjs`.
