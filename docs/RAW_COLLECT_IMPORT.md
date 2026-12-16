# Scoped import of verified raw Collect data

`ranr.gama.collect_import` admits only the two hash-anchored seven-measurement-day
episodes from the telemetry repair campaign. The producer source and all raw
bytes remain historical. One certificate covers one mode and one exact episode.

The verifier checks the current successor source, byte-identical Native kernel,
unchanged GAML, GIS, inputs, clocks and runtime dependencies against the verified
robot successor. The only further source delta allowed is the optional import
hook and its verifier. Projecting that hook out must recover the original
validation code exactly. The original fixed-only Native smoke parity and its
hash-linked evidence are reread. The ordinary raw, physical, lifecycle, duration
and artifact validators still execute through `evidence.validate_collection`.

Create a certificate only on a committed successor checkout, using `certify`
with the immutable evidence references and the selected sealed folder. This
operation validates raw data; it does not call calibration BUILD. Do not edit
historical manifests, concatenate infrastructure modes, or treat a seven-day
episode as seven independent seeds. The normal three-seed selector remains
strict. Calibration, predictive, MODEL and training gates do not transfer.

The optional Python gate does not alter GAML, Java operators or the direct
GAMA Platform 1.9.3 experiments in `models/main.gaml`. GUI use retains the
existing Native bundle setup. Import certificates bind the exact target source
and commit; source changes require a new review and a separately generated
certificate.
