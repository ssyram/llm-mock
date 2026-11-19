# Retired adapter-gated runtime test

The prior suite depended on an unspecified normalized replay adapter and made file-backed counter assertions. It was replaced by `target-runtime.test.mjs`, `target-errors.test.mjs`, and `target-cache.test.mjs`, which invoke the frozen `mock2.mjs`/real cache exports in local subprocesses.
