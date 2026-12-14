# Follow-on studies: results

Compared against the last accepted policy of the r1 chain: stage s4, run 2026-12-13_12-45-39_r1_s4_try1. Simulation only, one run each.

## 1. Staged training against one run from scratch

| Policy | Marks met | Stand still | Shove standing 0.8 | Start/stop/turn | Shove walking 0.8 | Top speed (m/s) | Threshold (cm) | Rough (cm) | Steps up/down (cm) | Ramp up/down (deg) |
|---|---|---|---|---|---|---|---|---|---|---|
| r1 staged (s4) | s1 s2 s4 | yes | 100% | no | 100% | 0.57 | 2 | 1 | 1 / 2 | 0 / 5 |
| from scratch, 4000 iterations (2026-12-14_04-58-42_scratch_final) | s1 s4 | yes | 90% | no | 100% | 0.53 | - | - | - / - | - / - |

The staged policy has had more training in total (about 3,200 iterations of walking before stage 1, plus every stage), so this is a comparison of recipes, not of equal budgets.

## 2. Extra tests on the final staged policy

**Payload while walking at 0.5 m/s** (share of robots that stay up):

- 0 kg: 100%
- 0.5 kg: 100%
- 1 kg: 100%
- 1.5 kg: 100%
- 2 kg: 100%
- 3 kg: 100%
- 4 kg: 100%

**Facing the same way after a shove, with heading hold:**

- shove 0.2 m/s: 100% stay up, turned up to 1 deg, end 0.83 deg off
- shove 0.4 m/s: 100% stay up, turned up to 5.58 deg, end 1.75 deg off
- shove 0.6 m/s: 100% stay up, turned up to 7.13 deg, end 1.64 deg off
- shove 0.8 m/s: 100% stay up, turned up to 10.01 deg, end 1.84 deg off
- shove 1 m/s: 94% stay up, turned up to 20.48 deg, end 1.96 deg off

**Slippery floor** (flat tile, walking at 0.3 m/s for 10 s; grip 1.0 is rubber on a dry floor, 0.2 is close to a wet tile). Earlier runs of this check gave erratic distances, so read it with care:

- grip 0.2: 100% stay up, walked 2.049 m, drift while standing 0.043 m
- grip 0.4: 100% stay up, walked 1.904 m, drift while standing 0.039 m
- grip 0.7: 100% stay up, walked 2.257 m, drift while standing 0.066 m
- grip 1.0: 100% stay up, walked 2.142 m, drift while standing 0.066 m
