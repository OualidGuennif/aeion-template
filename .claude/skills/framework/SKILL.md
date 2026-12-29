---
name: framework
description: Use when a requirement of a project specified in aeion-framework's AxiomSpec must change, or a behavior that several requirements bind - reads the change scope through tools/framework/axiom-api, keeps the @req annotations true, never edits a core requirement and writes disagreements to axiom-proposals.md. Not needed to change code in one area: reading the file shows its requirements.
---

# Framework

## Overview
In framework mode the requirements live in an AxiomSpec specification: the file `axiom.lock.json` vouches for in
this repository, or an aeion-framework service. The component docs explain how the code works; the specification says
what it must do. Rules:
`knowledge/components/framework-mode.md`, and the framework's agent protocol (playbook 03).

## When to use
To change a requirement, or a behavior that requirements of several areas bind. For a change in one area the briefs that a
read of the file loads are enough: keep them, and keep each `@req` true.
Session start prints `framework: on → <address>` or `framework: from <file>`.
With `framework: off`, and `@req` IDs in the code, the owner commits the specification and its lock or connects a service
(`tools/aeion-settings framework`); never connect it, or change the doc gate, yourself.

## Process
1. Find the requirements a change touches: the briefs a Read of the file loads, or
   `tools/framework/axiom-api trace --path <file>` (or `--symbol <name>`).
2. What one demands: `tools/framework/axiom-api node <ID>`. What binds it:
   `tools/framework/axiom-api context <ID>[,<ID>…]`.
3. Before changing behavior: `tools/framework/axiom-api context <IDs> --scope change`, and continue
   with the `more:` command it prints until `complete` is true. Put the IDs in the plan.
   Without a service only `node` answers here; the other questions go to a checkout of aeion-framework:
   `AxiomSpec/axiom.py context|trace|gaps <spec.json> …`, with `--cursor` for the next page. No checkout: say in the plan
   that the change scope was not read, and follow the `Linked:` IDs of the briefs with `node`.
4. Implement. Annotate the code that implements a requirement with a comment holding `@req` and its
   IDs on one line; keep every annotation true to the code you leave.
5. A request that goes against a requirement, a requirement that looks wrong, or two that conflict: keep the requirement and
   write no code that breaks it. Say it in your answer. When the owner wants the requirement changed, write the problem,
   where you saw it and what you propose to `axiom-proposals.md` at the root. A proposal is not a yes: the code waits for it.
6. With the service down, the briefs come from the specification of the pushed branch when its fingerprint
   matches `axiom.lock.json`; the read says so. The impact on other projects is then unknown.
7. Before sign-off: `tools/framework/axiom-api gaps --phase implementation` names what lost its
   place in the code. Report it; it is advice, the specification's tests decide.

## Rationalizations
| Excuse | Rebuttal |
| --- | --- |
| "The owner asked for it, so the requirement gives way" | The owner changes a requirement by naming it. A request that does not name it keeps it. |
| "I wrote the conflict down, so I can go on" | A note does not make the code right. Leave that part out until the requirement changes. |
| "I can fix the requirement myself" | An ordinary one, in a release of the specification of its own (`knowledge/operations/write-an-axiomspec.md`, step 6). A core one (risk critical) only the owner approves: propose it. |

## Red flags
An edit refused for unloaded briefs and worked around through the shell; a `@req` that names an ID the
code no longer implements; a change scope read without its last page.

## Verification
- [ ] The plan names the requirement IDs and the change scope was read to `complete: true`.
- [ ] Every `@req` added or kept matches the code beside it.
- [ ] Disagreements are in `axiom-proposals.md`, none worked around.
- [ ] `gaps --phase implementation` was run and reported, or the report says why it could not run.
