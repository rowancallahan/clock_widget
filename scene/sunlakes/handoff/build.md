# Build, ground, cabin and look: state at handoff

Written by the lead from the code and the last run; the previous owner stopped before writing notes, so read the diffs of build.py, cabin.py and ground.py first.
- v6 rendered end to end with real modules, --lod 512: peak 6.94 GB after the render; the 10 GB gate is in. The eye post, compare and orbit steps of v6 were cut off: run them.
- The cabin (cabin.py) is now a real building off-frame left. Its shadow now leans the right way (v6_side.jpg). Not yet measured against the corner (485,669) with the A11 gate.
- ground.py (dry shrub-steppe off the lawn) is written; not reviewed from the orbit views.
- Open: orbit check for holes and one-angle objects; geometry gates A1, A2, A4 fail partly because of the detectors (the tree crown at x 300); compare tables for v6; sunlit slopes and sky colour against SPEC.
- Sky, exposure and eye post were finished by another session: EV_BIAS +2.23, AIRLIGHT_K 0.5, shadow compression 0.85, CH_MAX 0.972. v4b mean dE 9.8.
- july season: never rendered full-frame.
