# Updates

## Movement definitions

Unilateral exercises should implicitly mean both sides when reps are stated.
For example, `pistol-squat: 3x4` means I did 3 sets of 4 reps on _each_ leg.
For now, this will be captured with the word 'unilateral' in a `tag` in the definition

## Named sessions

`progress` shows what changed in each session since the last one of the same name. Still open: how a named
session's total volume and sRPE trend over many repeats (for a given alt-emom, progress across months).

## Cardio zones

Similar to sRPE (`srpe:`), I'd like to track my cardio zones as well for specific runs (and maybe other modalities later on).
It would be the 1-5 system (don't know what it is call) but mostly using 2-5.
Currently I have a `zone-2-run` movement, I could do that or have a note in the session, I'll stick with this for now.

For other levels, I'd like to do the norwegian 4x4 method for more vo2 max training, so that'd be zone 4 or 5.
Measures will be subjective since I do not have a heart rate monitor (and do not want to get one), but I think this will be sufficient.
I will also use the sRPE scores on these sessions because they will certainly need to be included in the calcs.
Zone 3 is not as important as the literature suggests its not that useful if you are doing a lot of zone 2 and sufficient amounts of 4/5.

## Protocol metadata

I'd like to add metadata to a session, both ad-hoc and standard session so I can know the full layout 3 years from now.
Items would include EMOM, AMRAP, Alt-EMOM, Tabata, RFT, Ladder, Complex, etc.
I would need some standard nomenclature to describe the scheme fully, though some would be implicit in the session movements.
And certain protocols will require certain metadata.
Alt-EMOM would require a list of movements and duration for set (if not a minute but say 30 seconds), duration would be derived later from the interval and total sets.

A first vocabulary for the session's `format:` field exists (`"emom PT2M"`, `"intervals PT4M:PT3M"`,
`"superset 2-3-2"`, …): see `formats` in `docs/plugins.md`. Defining a named protocol once, in full, is TODO #6.

There may need to be some provision for specifying target work/rest ratios, but that might get too verbose and could probably be handled with some text metadata instead of a proper data structure.

However this is defined, it should be once for the named session, in some sort of session ID data structure so that its not repeated everywhere the session is used.
