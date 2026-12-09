# R1-05A | Adapter-driven parsed-TM observations

**Status:** local host-SIL observation consumer; not independent greenfield acceptance.
Run: `g1-cplus-db3c1d041d16`. Adapter artifact SHA256: `84c1606521896ee74c846739354fe9c4c5d7bc6baa6b39bdc628f0a9a947495e`.
Core Input Set SHA256: `578f6f8a0d390ac77d4d318ebc8343dab2487d565dde15af1ed395fcc7a5439b`.

| Window | Decoded HK1 raw | Decoded HK3 mode | Frozen verdict |
|---|---|---|---|
| first | `[650, 650]` | `[1, 1, 1, 1, 1]` | `INDETERMINATE` |
| second | `[650, 650, 650, 650, 650]` | `[1, 1, 1, 1, 1]` | `ADMISSIBLE` |

PUS packet application-data fields were decoded using adapter-produced HK SID, offset,
width, raw signedness, linear conversion, mode mapping and event ID/severity metadata.
The simulator and original frozen v0.4 verdicts remain owned by the PoC/openSVF.
This is parsed TM, not authenticated wire capture or spacecraft recovery authorization.
