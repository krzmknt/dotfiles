#!/bin/bash
# Opt-in (./install --with chokepoint): machine monitoring with chokepoint, a
# private repository (github.com/krzmknt/chokepoint). macOS only.
#
# The role and the secrets come from ~/.config/chokepoint/install.env, which is
# not tracked (see CHOKEPOINT_INSTALL_ENV_EXAMPLE below):
#   hub    run the hub (Docker) on this machine and send this machine's data to it;
#          on the first run, restores CHOKEPOINT_HUB_BACKUP if it is set
#   agent  send this machine's data to the hub at CHOKEPOINT_HUB_URL
# Without the file, a machine that already has the agent is re-applied with its
# previous settings.

CHOKEPOINT_REPO="${CHOKEPOINT_REPO:-krzmknt/chokepoint}"
CHOKEPOINT_DIR="${CHOKEPOINT_DIR:-$HOME/ghq/github.com/$CHOKEPOINT_REPO}"
CHOKEPOINT_INSTALL_ENV="${CHOKEPOINT_INSTALL_ENV:-$HOME/.config/chokepoint/install.env}"
CHOKEPOINT_AGENT_ENV="${CHOKEPOINT_AGENT_ENV:-$(brew_prefix 2>/dev/null || echo /opt/homebrew)/etc/alloy/config.env}"

CHOKEPOINT_INSTALL_ENV_EXAMPLE='# ~/.config/chokepoint/install.env (chmod 600)
CHOKEPOINT_ROLE=agent                          # hub or agent
# agent: values from the hub'"'"'s hub/.env
CHOKEPOINT_HUB_URL=http://<hub tailscale name>:9000
CHOKEPOINT_PASSWORD=<CHOKEPOINT_PASSWORD>
CHOKEPOINT_GRAFANA_TOKEN=<CHOKEPOINT_GRAFANA_TOKEN>
# hub: optional, a file made by hub/backup.sh on the old hub
#CHOKEPOINT_HUB_BACKUP=$HOME/chokepoint-hub.tar
# optional: the name shown in the dashboards (default: LocalHostName)
#CHOKEPOINT_HOST=mac-mini'

# read_value FILE KEY: the last KEY=value in FILE, without sourcing it.
read_value() {
  sed -n "s/^$2=//p" "$1" 2>/dev/null | tail -n 1 | sed "s/^['\"]//; s/['\"]\$//"
}

# Secrets are passed as arguments, so dry-run prints the command without them.
run_secret() { # DESCRIPTION CMD...
  local what=$1
  shift
  if [[ "$DRY_RUN" == 1 ]]; then
    log_info "[dry-run] $what"
    return 0
  fi
  "$@"
}

chokepoint_repo() {
  if [[ -d "$CHOKEPOINT_DIR/.git" ]]; then
    if [[ -n "$(git -C "$CHOKEPOINT_DIR" status --porcelain --untracked-files=no 2>/dev/null)" ]]; then
      log_warn "$CHOKEPOINT_DIR has local changes; not updating it"
    else
      retry 2 run_cmd git -C "$CHOKEPOINT_DIR" pull --ff-only --quiet ||
        log_warn "could not update $CHOKEPOINT_DIR; using the current checkout"
    fi
    return 0
  fi
  [[ ! -e "$CHOKEPOINT_DIR" ]] || die "$CHOKEPOINT_DIR exists but is not a git repository"
  has gh || die "gh is not installed (run the packages step first)"
  gh auth status >/dev/null 2>&1 ||
    die "$CHOKEPOINT_REPO is private: run 'gh auth login' first, then ./install --only chokepoint"
  run_cmd mkdir -p "$(dirname "$CHOKEPOINT_DIR")"
  retry 2 run_cmd gh repo clone "$CHOKEPOINT_REPO" "$CHOKEPOINT_DIR" -- --quiet
}

chokepoint_hub() {
  local backup hub_env="$CHOKEPOINT_DIR/hub/.env"
  backup="$(read_value "$CHOKEPOINT_INSTALL_ENV" CHOKEPOINT_HUB_BACKUP)"
  backup="${backup/#\$HOME/$HOME}"
  if [[ ! -f "$hub_env" && -n "$backup" ]]; then
    [[ -f "$backup" ]] || die "CHOKEPOINT_HUB_BACKUP: $backup not found"
    log_info "restoring the hub from $backup"
    run_cmd "$CHOKEPOINT_DIR/hub/restore.sh" "$backup"
  else
    run_cmd "$CHOKEPOINT_DIR/hub/install.sh"
  fi
  [[ "$DRY_RUN" == 1 ]] && return 0
  # This machine sends to its own hub.
  CP_HUB_URL=http://127.0.0.1:9000
  CP_GRAFANA_URL=http://127.0.0.1:3000
  CP_PASSWORD="$(read_value "$hub_env" CHOKEPOINT_PASSWORD)"
  CP_GRAFANA_TOKEN="$(read_value "$hub_env" CHOKEPOINT_GRAFANA_TOKEN)"
}

chokepoint_agent() {
  local args=(--user chokepoint --claude-code)
  [[ -n "$CP_HUB_URL" ]] && args+=(--hub "$CP_HUB_URL")
  [[ -n "$CP_PASSWORD" ]] && args+=(--password "$CP_PASSWORD")
  [[ -n "$CP_HOST" ]] && args+=(--host "$CP_HOST")
  [[ -n "$CP_GRAFANA_URL" ]] && args+=(--grafana-url "$CP_GRAFANA_URL")
  [[ -n "$CP_GRAFANA_TOKEN" ]] && args+=(--grafana-token "$CP_GRAFANA_TOKEN")
  run_secret "agent/macos/install.sh (hub ${CP_HUB_URL:-from the previous config})" \
    "$CHOKEPOINT_DIR/agent/macos/install.sh" "${args[@]}"
}

chokepoint_step() {
  if [[ "$OS" != macos ]]; then
    log_warn "chokepoint: only macOS is automated; on Linux run agent/linux/install.sh by hand"
    return 0
  fi

  local role=''
  CP_HUB_URL='' CP_PASSWORD='' CP_GRAFANA_URL='' CP_GRAFANA_TOKEN='' CP_HOST=''
  if [[ -f "$CHOKEPOINT_INSTALL_ENV" ]]; then
    role="$(read_value "$CHOKEPOINT_INSTALL_ENV" CHOKEPOINT_ROLE)"
    CP_HOST="$(read_value "$CHOKEPOINT_INSTALL_ENV" CHOKEPOINT_HOST)"
  elif [[ -f "$CHOKEPOINT_AGENT_ENV" ]]; then
    role=reapply
  else
    log_error "no $CHOKEPOINT_INSTALL_ENV; create it like this:"
    printf '%s\n' "$CHOKEPOINT_INSTALL_ENV_EXAMPLE" >&2
    return 1
  fi

  case "$role" in
    hub | agent | reapply) ;;
    *) die "CHOKEPOINT_ROLE must be hub or agent (got '${role}') in $CHOKEPOINT_INSTALL_ENV" ;;
  esac

  chokepoint_repo
  case "$role" in
    hub) chokepoint_hub ;;
    agent)
      CP_HUB_URL="$(read_value "$CHOKEPOINT_INSTALL_ENV" CHOKEPOINT_HUB_URL)"
      CP_PASSWORD="$(read_value "$CHOKEPOINT_INSTALL_ENV" CHOKEPOINT_PASSWORD)"
      CP_GRAFANA_TOKEN="$(read_value "$CHOKEPOINT_INSTALL_ENV" CHOKEPOINT_GRAFANA_TOKEN)"
      CP_GRAFANA_URL="$(read_value "$CHOKEPOINT_INSTALL_ENV" CHOKEPOINT_GRAFANA_URL)"
      if [[ -z "$CP_GRAFANA_URL" && -n "$CP_HUB_URL" ]]; then
        CP_GRAFANA_URL="$(echo "$CP_HUB_URL" | sed -E 's#:[0-9]+/?$##'):3000"
      fi
      if [[ ! -f "$CHOKEPOINT_AGENT_ENV" ]]; then
        local key
        for key in CP_HUB_URL CP_PASSWORD CP_GRAFANA_TOKEN; do
          [[ -n "${!key}" ]] || die "${key/CP_/CHOKEPOINT_} is missing in $CHOKEPOINT_INSTALL_ENV"
        done
      fi
      ;;
  esac
  chokepoint_agent
  log_ok "chokepoint: $role done; start a new Claude Code session to use the plugin"
}

step_main chokepoint_step
