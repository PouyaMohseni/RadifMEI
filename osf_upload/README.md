# Radif edition and notation-convention dataset

Supplementary data for *Formalizing radif notation for digital representation*: the 29 radif editions encoded with the model of Figure 6.

- `radif_model.json`: all entities, one array each. References use ids; `null` means not stated in any source.
- `vocabulary.csv` / `vocabulary.json`: every semantic identifier with its Persian term, gloss, class, formal expression and usage counts (the JSON adds positional rules and sources).
- `glyphs/`: glyph images cited by the `glyph` fields (underlying Figures 3 and 4).

Unresolved glyphs are kept in `uncertainty`, with their candidate readings, rather than given a semantic identifier.
