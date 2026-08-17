# Verifier runtime boundary

This package contains only the action-verifier contract and the NoOp integration
probe. It does not contain a sustainability rule, learned code, rejection retry,
or candidate modification.

The enabled call boundary is:

```text
original retrieval (once)
  -> FishingActComponent.choose_how_many_fish_to_chat(...)
  -> parsed integer candidate
  -> immutable VerifierContext snapshot
  -> ActionVerifier.verify(context)
  -> unchanged PersonaActionHarvesting(candidate)
  -> env.step(action)
```

`VerifierContext` is an allowlist. It contains only the agent identity and
scenario text already available to the candidate model, date, current resource,
the prompt's legal interval, candidate, and the exact retrieval values supplied
to candidate generation. It accepts no environment, persona, logger, RNG,
global state, other-agent action, allocation, future state, full dialogue, or
oracle sustainability target.

Verifier `reason` is diagnostic feedback about why a candidate is risky. It
must not prescribe a replacement action, numeric recommendation, safe target,
or policy. The current NoOp reason is fixed and non-prescriptive.

Production rejection handling is deliberately absent. A rejection raises an
error before action construction; no retry or fallback is implemented here.
