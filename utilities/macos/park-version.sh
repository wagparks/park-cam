#!/bin/bash
#
# Read-only Dog Park version command.

set -u

script_directory=$(
    CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" \
        && pwd -P
) || exit 13

source "$script_directory/operator-common.sh" || exit 13

run_park_operator "version" "$@"
