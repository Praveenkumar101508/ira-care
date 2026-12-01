# Why fall v4 lost nine falls (round 13, post-hoc, diagnostic only)

D-119 rejected v4 on the IPqM-Fall hold-out. This note reads the nine lost falls to see why, so a future
candidate can avoid the same mistake. It changes nothing: the gate stays frozen and rejected, and the shipped
pipeline is unchanged. IPqM-Fall is already spent as a hold-out (its protocol says a further candidate needs a
further independent set), so reading it here contaminates nothing not already used.

Method: for every wrist fall recording on which the shipped pipeline raised (1,023), the six gate features at
the first raise, comparing the nine v4 dropped with the 1,014 it kept. The script is
`scripts/eval/fall_v4_gate.py`'s own `features`, with the frozen `fall_v4_gate.json`.

| Feature (first raise) | Lost by v4, median | Kept, median |
| --- | --- | --- |
| Movement after the impact, `post_sd_g` | **0.409 g** | 0.013 g |
| Impacts in the window | **7** | 3 |
| Movement before, `pre_sd_g` | 0.427 g | 0.190 g |
| Orientation change, `turn_deg` | 64.7° | 79.3° |
| Peak, `peak_g` | 4.99 g | 5.50 g |
| Offset after, `post_offset_g` | 0.041 g | 0.012 g |

**Finding.** Every lost fall is one where the wrist kept moving after the impact. These are people struggling,
pushing up or trying to rise. v4's premise was that a wrist which keeps moving after an impact was not a fall.
On these falls that premise is wrong, and they are exactly the falls where a person may be hurt and unable to
get up. Participant 6 accounts for five of the nine, and FALL1 (backward) for five.

**For the next candidate.** Movement after an impact is not evidence against a fall. A future gate should look
for a return to a normal upright pattern, such as standing or walking resumed, rather than any movement. It
should be judged first on falls followed by struggle, and evaluated on a new independent set.
