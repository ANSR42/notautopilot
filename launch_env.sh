#!/usr/bin/env bash

export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1

# On AGNOS, prefer the managed venv runtime (has required Python deps like pyzmq).
if [ -x /usr/local/venv/bin/python3 ]; then
  export PATH="/usr/local/venv/bin:${PATH}"
fi

# models get lower priority than ui
# - ui is ~5ms
# - modeld is 20ms
# - DM is 10ms
# in order to run ui at 60fps (16.67ms), we need to allow
# it to preempt the model workloads. we have enough
# headroom for this until ui is moved to the CPU.
export QCOM_PRIORITY=12

# StarPilotHQ/StarPilot stable 8809f9f (StarPilot 7.1) pins AGNOS 20.8.3
# (launch_env.sh and agnos.json). This branch pins the same OS. A device
# that already runs it is never asked to flash anything.
if [ -z "$AGNOS_VERSION" ]; then
  export AGNOS_VERSION="20.8.3"
fi

if [ -z "$AGNOS_ACCEPTED_VERSIONS" ]; then
  # launch_chffrplus.sh and updated.py run the AGNOS updater only when /VERSION
  # is outside this list. Older entries stay so older installs still boot.
  # 20.8.3 is the StarPilot 7.1 image. 20.8 is the upstream AGNOS VERSION string.
  export AGNOS_ACCEPTED_VERSIONS="19.8.1 19.8.2 19.9 20.2-starpilot.1 20.2.1 20.5.1 20.5.2 20.5.3 20.5.4 20.5.5 20.6.1 20.8 20.8.3"
  # Never flash a device that already runs AGNOS 20 or newer. A newer image
  # than the manifest is kept, not replaced with an older one.
  AGNOS_INSTALLED_VERSION=""
  if [ -r "${AGNOS_VERSION_FILE:-/VERSION}" ]; then
    AGNOS_INSTALLED_VERSION="$(< "${AGNOS_VERSION_FILE:-/VERSION}")"
  fi
  case "${AGNOS_INSTALLED_VERSION%%.*}" in
    ''|*[!0-9]*) ;;
    *)
      if [ "${AGNOS_INSTALLED_VERSION%%.*}" -ge 20 ]; then
        export AGNOS_ACCEPTED_VERSIONS="$AGNOS_ACCEPTED_VERSIONS $AGNOS_INSTALLED_VERSION"
      fi
      ;;
  esac
  unset AGNOS_INSTALLED_VERSION
fi

export STAGING_ROOT="/data/safe_staging"

# StarPilot variables (only available after StarPilot is installed to /data/openpilot)
if [ -x /data/openpilot/starpilot/system/environment_variables ]; then
  eval "$(/data/openpilot/starpilot/system/environment_variables)"
fi
