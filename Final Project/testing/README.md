# Testing evidence and interpretation

The [engineering archive](https://drive.google.com/drive/folders/15Jh5JVD9ZVloHM8IEAdjbCOZ6sViju2Z?usp=drive_link) contains the original November 30 bench logs, including `WakeFrame_Phase1_Fusion_Test_02.csv`. The two compared rest alert rows have closure durations of 2.0162 and 1.0082 seconds. The reduction is `(2.0162 - 1.0082) / 2.0162 = 49.995%`. This is a single paired comparison of the configured fusion rule, not independent validation of accuracy or end-to-end latency. The raw logs are not included here pending privacy review.

The December 7 participant wrapper saved derived eye and IMU readings, fusion state and alerts in sensor CSVs. It recorded voluntary consent and used a separate optional identifier store. Sessions without surveys were retained as recorded demonstrations; no ratings were inferred from their sensor data. Original records and the reconciliation audit remain private. The Pi audit required a nonempty header, at least one correctly sized data row, no malformed rows, a listed sensor file and exit code zero. This is structural completeness, not signal quality or detection accuracy.

The [aggregate JSON](aggregate_results.json) contains the summary from the recovered audit and survey table. 17 active sessions yielded 21 attempted trials, 20 valid recordings (17 audio, 3 LED) and four completed questionnaires. The four formal records account for seven trials; 12 demo-only records account for 13 valid trials; the last session is excluded from the recorded-trial count. Two earlier false tests and one merged source session are not additional active records. The survey scale was clarified in V2. One V1 response was reverse-coded after the operator confirmed the intended scale; two V1 directions remain independently unconfirmed. A recovered original questionnaire replaced an interim manually supplied rating. One respondent was on the team. Only two respondents experienced both modes.

## Test protocol for replication

1. Verify stationary bench hardware, cooling, lighting, electrical load and cable routing. Obtain voluntary consent separately for data and any media use. Do not induce sleep deprivation.
2. Calibrate the neutral IMU pose with the device held in a reproducible orientation. Confirm normal open-eye tracking and ordinary blinks.
3. Test controlled eye closure, a simulated head-motion event, and combined cues. Record a ground-truth event timeline if evaluating accuracy. Do not use the prototype for driving or clinical monitoring.
4. Exercise A/B/C, cancellation, mode switching and fatigue-priority behavior. Observe failures, comfort, usability and operator intervention.
5. Invite feedback with anchored scales (1 = very difficult/confusing/not helpful; 5 = very easy/intuitive/extremely helpful), feedback preference, distraction, design improvements and anticipated use. Keep optional identifiers separate. Use only approved aggregate findings for publication.

See [user-testing materials](https://drive.google.com/drive/folders/13gbuC_OGg7sepQAyB7rTMDaA4bSyua2J?usp=drive_link) and [demo media](https://drive.google.com/drive/folders/1eEAikYM9xt9hAQgiQ7-AMDDl-ZExSHye?usp=drive_link).