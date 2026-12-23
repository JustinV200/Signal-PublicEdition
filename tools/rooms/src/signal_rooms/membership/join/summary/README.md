# membership/join/summary

What a joiner is shown before joining: `texts.py` (mode lines, what each mode allows (D13), join
report, IP notice, Full trust warning), `names.py` (names members gave in the log), `labels.py`
(you / known / different key / new), `build.py` (`build_summary`, `person_maker`). The summary's
`hash` is committed in the join request. See `../README.md`.

Names are compared after NFKC, dropping characters that show nothing, collapsing spaces and
casefolding. Look-alike letters from other alphabets (a Cyrillic "а" for a Latin "a") are not
caught: the fingerprint is what identifies a person.
