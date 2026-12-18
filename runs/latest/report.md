# CellPulse: operations run report

Cells: **12** · Faults injected: **10** · Fault severity: **0.4** · Diagnoser: **models:/cellpulse-diagnoser@champion** · Seed: **2026**

## Summary

| Metric | Value |
|---|---|
| Faults detected (recall) | 100% |
| Incidents that were real faults (precision) | 100% |
| False incidents | 0 |
| Mean time to detect | 1.0 h |
| Correct root cause | 100% |
| Fixable faults resolved automatically and verified | 100% |
| Escalated to an engineer | 2 |
| Fault-hours avoided by automatic fixes | 146 |

## Faults and what the agent did

| Cell | True fault | Detected after | Diagnosis | Action | Outcome |
|---|---|---|---|---|---|
| 11 | antenna_tilt | 1 h | antenna_tilt | reduce_downtilt | resolved |
| 3 | interference | 1 h | interference | escalate | closed |
| 10 | congestion | 1 h | congestion | offload_to_neighbours | resolved |
| 1 | sleeping_cell | 1 h | sleeping_cell | reset_radio_unit | resolved |
| 0 | handover_misconfig | 1 h | handover_misconfig | restore_handover_params | resolved |
| 4 | antenna_tilt | 1 h | antenna_tilt | reduce_downtilt | resolved |
| 7 | interference | 1 h | interference | escalate | closed |
| 5 | congestion | 1 h | congestion | offload_to_neighbours | resolved |
| 8 | sleeping_cell | 1 h | sleeping_cell | reset_radio_unit | resolved |
| 6 | handover_misconfig | 1 h | handover_misconfig | restore_handover_params | resolved |

## The faults, KPI by KPI

![faults](faults.png)

## Agent log

```
[hour 358] cell  4: INCIDENT #1 ANTENNA_TILT: The model reads this as antenna_tilt (97% confidence). -> Reducing the electrical downtilt by 2 degrees (remote electrical tilt).
[hour 358] cell  4: Applied 'reduce_downtilt'. Verifying over the next 3 hours.
[hour 361] cell  4: VERIFIED: normal for 3 hours. Incident #1 resolved automatically.
[hour 359] cell  1: INCIDENT #2 SLEEPING_CELL: The model reads this as sleeping_cell (100% confidence). -> Resetting the radio unit remotely.
[hour 359] cell  1: Applied 'reset_radio_unit'. Verifying over the next 3 hours.
[hour 362] cell  1: VERIFIED: normal for 3 hours. Incident #2 resolved automatically.
[hour 373] cell  0: INCIDENT #3 HANDOVER_MISCONFIG: The model reads this as handover_misconfig (100% confidence). -> Restoring the neighbour list and handover thresholds to the last known good set.
[hour 373] cell  0: Applied 'restore_handover_params'. Verifying over the next 3 hours.
[hour 376] cell  0: VERIFIED: normal for 3 hours. Incident #3 resolved automatically.
[hour 378] cell 11: INCIDENT #4 ANTENNA_TILT: The model reads this as antenna_tilt (98% confidence). -> Reducing the electrical downtilt by 2 degrees (remote electrical tilt).
[hour 378] cell 11: Applied 'reduce_downtilt'. Verifying over the next 3 hours.
[hour 381] cell 11: VERIFIED: normal for 3 hours. Incident #4 resolved automatically.
[hour 383] cell 10: INCIDENT #5 CONGESTION: The model reads this as congestion (99% confidence). -> Raising the handover offset to neighbouring cells by 3 dB to share the load.
[hour 383] cell 10: Applied 'offload_to_neighbours'. Verifying over the next 3 hours.
[hour 386] cell 10: VERIFIED: normal for 3 hours. Incident #5 resolved automatically.
[hour 394] cell  5: INCIDENT #6 CONGESTION: The model reads this as congestion (99% confidence). -> Raising the handover offset to neighbouring cells by 3 dB to share the load.
[hour 394] cell  5: Applied 'offload_to_neighbours'. Verifying over the next 3 hours.
[hour 397] cell  5: VERIFIED: normal for 3 hours. Incident #6 resolved automatically.
[hour 397] cell  7: INCIDENT #7 INTERFERENCE: The model reads this as interference (97% confidence). -> Interference comes from outside the network, so no cell setting removes it. Raising a ticket for a spectrum scan.
[hour 397] cell  7: ESCALATED to an engineer.
[hour 416] cell  7: Back to normal. Incident #7 closed.
[hour 410] cell  6: INCIDENT #8 HANDOVER_MISCONFIG: The model reads this as handover_misconfig (100% confidence). -> Restoring the neighbour list and handover thresholds to the last known good set.
[hour 410] cell  6: Applied 'restore_handover_params'. Verifying over the next 3 hours.
[hour 413] cell  6: VERIFIED: normal for 3 hours. Incident #8 resolved automatically.
[hour 431] cell  8: INCIDENT #9 SLEEPING_CELL: The model reads this as sleeping_cell (100% confidence). -> Resetting the radio unit remotely.
[hour 431] cell  8: Applied 'reset_radio_unit'. Verifying over the next 3 hours.
[hour 434] cell  8: VERIFIED: normal for 3 hours. Incident #9 resolved automatically.
[hour 450] cell  3: INCIDENT #10 INTERFERENCE: The model reads this as interference (99% confidence). -> Interference comes from outside the network, so no cell setting removes it. Raising a ticket for a spectrum scan.
[hour 450] cell  3: ESCALATED to an engineer.
[hour 479] cell  3: Back to normal. Incident #10 closed.
```
