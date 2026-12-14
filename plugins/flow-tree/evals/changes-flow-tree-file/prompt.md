---
tags: [skill-creator]
runs: 1
max_turns: 60
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

/flow-tree:flow-tree purchase-flow.html in this folder is the flow tree for our shop checkout (v1.2). two changes came out of yesterday's review, can you update it?

1. payment screen: add a "Use a gift card" link. it calls POST /checkouts/{id}/gift-card with the code. 200 = balance applied, the total updates and they stay on the payment screen. 422 = invalid code, show "That gift card code is not valid"
2. rename the "Shipping" screen to "Delivery details"

QA has UI tests on the current ids, so tell me if any of this breaks them

Input files: purchase-flow.html
