# pstack model configuration. One line per role. Delete a line to fall back to the skill default.
# `inherit-parent` or `auto` as a value: the role runs on the parent chat model (omit the `model` of the `Agent` call and spawn `general-purpose`). Alias entries in a panel list still count toward its fan-out.
# Routine work with no role line below (searching, listing files, read-only exploration, mechanical edits): haiku.
# defaults: 3
# budget: large (xhigh)
feature, refactoring: sonnet high
bug-fix: sonnet high
perf-issue: sonnet high
hillclimb: sonnet high
judgment and prose: fable high
arena runners: fable high, sonnet high
arena cross-judge pool: fable high, sonnet high
swarm workers: haiku medium
interrogate reviewers: fable high, sonnet high
