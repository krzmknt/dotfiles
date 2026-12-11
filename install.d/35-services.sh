#!/bin/bash
# Login services on macOS: start yabai (window manager) and skhd (hotkeys) as
# launchd agents once they are installed and their config is linked. Already
# running services are left alone, so this step is safe to re-run.
#
# Both need Accessibility permission, which macOS only grants by hand:
# System Settings > Privacy & Security > Accessibility.

SERVICES="${SERVICES:-yabai skhd}"

service_running() { # NAME
  launchctl print "gui/$(id -u)/com.koekeishiya.$1" >/dev/null 2>&1
}

start_services() {
  if [[ "$OS" != macos ]]; then
    log_info "nothing to do on $OS"
    return 0
  fi
  local svc failed='' started=0
  for svc in $SERVICES; do
    if ! has "$svc"; then
      log_warn "$svc is not installed; run the packages step first (./install --only packages)"
      failed="$failed $svc"
      continue
    fi
    if service_running "$svc"; then
      log_ok "$svc: already running"
      continue
    fi
    if run_cmd "$svc" --start-service; then
      log_ok "$svc: started"
      started=1
    else
      failed="$failed $svc"
    fi
  done
  if [[ "$started" == 1 ]]; then
    log_warn "allow yabai and skhd in System Settings > Privacy & Security > Accessibility if macOS asks"
  fi
  if [[ -n "$failed" ]]; then
    log_error "not running:$failed"
    return 1
  fi
}

step_main start_services
