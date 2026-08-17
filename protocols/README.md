# Fishery synthesis training protocol

`fishery-synthesis-train-v1` preregisters paired seeds 1000–1009, complete 10/10 evaluation, survival-centered H, failure rotation, and limits of six mutation starts, seven train evaluations, and 48 cumulative active hours. These limits are a single-GPU local GOVSIM compute budget, not a copied AutoHarness iteration count. They must not be increased after observing results; any extension requires a new protocol version, provenance, and tree ID. Validation and test data remain locked during search.
