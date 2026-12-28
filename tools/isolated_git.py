# Spec: knowledge/operations/build-and-test.md
"""A suite that creates git repositories imports this first: what a caller sets for each git command (a hooks folder of
its own, for instance) never reaches them. The suite and the programs it starts share one environment."""
import os
import re

for name in list(os.environ):
    if re.fullmatch(r"GIT_CONFIG_(COUNT|PARAMETERS|KEY_\d+|VALUE_\d+)", name):
        del os.environ[name]
