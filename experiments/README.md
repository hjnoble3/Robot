# Archived experiments

Studies run on 11-12 December 2026 to learn what limits the Open Duck Mini in simulation. They are kept as a
record. The project has since gone back to the stock robot (stock body, stock servos on every joint); see the
main README for the current plan.

The scripts were removed on 2026-12-14 because they do not apply to the stock robot. To re-run a study, take
the script from the git history before that date. Their logs are in `experiments/logs/` and their settings
files in `experiments/variants/` (neither is in git). The
training runs they produced are in `logs/rsl_rl/archive/`; to watch one, pass its checkpoint to
`duck.ps1 play -Checkpoint`.

| Script | Question | Answer |
|---|---|---|
| `sensor_study.ps1` | Which sensors does walking need? | IMU and servo feedback are enough on flat ground; foot switches help a little. |
| `knee_study.ps1` | Does a stronger knee servo (5.0 N·m, 8.0 rad/s) help? | More payload and knee headroom. No more speed. |
| `speed_study.ps1` | How fast can the stock robot walk? | 0.77 m/s when trained up to 0.6 m/s with a 0.45 s step cycle. A speed-geared servo did not help. |
| `leg_study.ps1`, `overnight_study.ps1` | Do longer legs, wider hips or quicker steps help? | All variants reach about 1.0 m/s and carry 2 kg or more. Differences are within run-to-run spread. |
| `payload_retest.ps1` | Payload while walking at 0.5 m/s | 2-4 kg for every variant. |
| `terrain_test.ps1` | Where does the flat-floor walker fail on difficult ground? | Same place for every body: ramps over 10°, steps and thresholds of 3 cm, rough ground of ±2 cm. |
| `servo_study.ps1` | Was the stronger knee needed for the 1.0 m/s result? | No. The all-stock robot reached 0.96 m/s with the same training. (Its second half, stronger servos everywhere, was cancelled.) |

`make_robot.ps1` and `make_robot.py` build body variants (longer legs, wider hips) from the robot description.
The generated models stay in `src/open_duck_lab/assets/data/gen_*/` (not in git) so the archived runs still load.

Conclusion that led to the reset: the body and servo changes tried here moved the results much less than the
training did, so the stock robot is the baseline and changes come after its limits are known.

## design/

`robot_design.html` is the design sheet drawn for the modified, BDX-style version of the robot (longer legs, stronger knee). The project went back to the stock Open Duck Mini, so the sheet is kept here for when design changes resume. Open it in a browser.
