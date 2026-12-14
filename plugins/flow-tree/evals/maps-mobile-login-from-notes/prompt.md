---
tags: [skill-creator]
runs: 1
max_turns: 60
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

/flow-tree:flow-tree im the PM for Stride, our running app (iOS + Android). can you map the phone-number login as a flow tree, so eng, QA and analytics all work from the same spec? rough notes from the kickoff:

- Welcome -> enter phone number -> we text a 6 digit code -> enter the code
- new number: they pick a display name, then Home. known number: straight to Home
- right after the first login we ask for notifications. our own explainer screen first, then the OS prompt
- backend so far: POST /auth/otp sends the code, POST /auth/otp/verify checks it. the other endpoints aren't designed yet
- analytics wants an event for every screen and for every failure

save the page as login-flow.html in this folder
