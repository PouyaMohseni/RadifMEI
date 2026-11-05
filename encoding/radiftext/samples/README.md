# Tar samples

`berklee-bisa-persian-tar/` holds one-shots from the **Persian Tar Sample Pack** of the Berklee Intersectional
Soundbox Archive (BISA), https://remix.berklee.edu/bisa-persian-tar/ — Erfan Hessampour (tar), Yangyang Hua
(recording engineer), Shuyi Xiong (editor). Released under a **CC BY** license.

`tar/` is what the editor's player loads, made from them by `tools/prepare_samples.py`: mono, 24 kHz, trimmed to
the pluck, with each sample's measured pitch in `tar/manifest.json`. `pluck-*` are the "Forte" one-shots (one
stroke), the only ones used. The "Dor" one-shots are recorded dorrāb gestures (three strokes about 75 ms apart, the
third the strongest), not riz; they are not used, since riz and dorrāb are written out in `../gestures.json` and
struck stroke by stroke.
