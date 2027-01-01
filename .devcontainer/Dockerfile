# syntax=docker/dockerfile:1
# Everything the template and its agents need, for people who do not install it on their own machine.
FROM node:24-trixie-slim@sha256:dba4ec110a0d6a2f5c030319586a231e634325e344b80577e25f9cbf303aa6f7 AS node

FROM python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl gh git jq less openssh-client procps ripgrep \
    && rm -rf /var/lib/apt/lists/*
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
# The agents, as npm packages. Another choice: docker compose build --build-arg AGENTS="…"
ARG AGENTS="@anthropic-ai/claude-code@2.1.346 @openai/codex@0.177.3 @earendil-works/pi-coding-agent@1.10.0"
# Nothing published after this day is installed, the packages the agents ask for included. Two weeks old or more when you change it.
ARG BEFORE=2026-12-18
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && npm install --global --ignore-scripts --before="$BEFORE" --no-fund --no-audit --no-update-notifier $AGENTS \
# The one install script that runs: it puts Claude Code's program for this machine in its place.
    && claude="$(npm root --global)/@anthropic-ai/claude-code/install.cjs" && { [ ! -f "$claude" ] || node "$claude"; } \
    && npm cache clean --force
# On Linux, files you share keep your user number: --build-arg UID=$(id -u)
ARG UID=1000
RUN useradd --create-home --uid "$UID" --shell /bin/bash dev \
    && mkdir -p /workspaces && chown dev /workspaces \
    && git config --system --add safe.directory '/workspaces/*'
# Codex cannot start its own sandbox inside a container: the container is the sandbox.
RUN mkdir -p /etc/codex && echo 'sandbox_mode = "danger-full-access"' > /etc/codex/config.toml
# An agent that updates itself would leave the versions tested here.
ENV DISABLE_AUTOUPDATER=1
USER dev
WORKDIR /workspaces
CMD ["bash"]
