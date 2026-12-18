#!/bin/bash
#
# Shared implementation for read-only operator wrappers.
# Compatible with the Bash version supplied by macOS.
# JSON formatting uses the existing Python environment.

set -u
set -o pipefail

wrapper_error() {
    local code="$1"
    local message="$2"

    printf \
        '{"source":"macos_wrapper","success":false,"error":{"code":"%s","message":"%s"}}\n' \
        "$code" "$message" >&2
}

run_park_operator() {
    local operation="$1"
    shift

    local raw=0
    local script_directory
    local project_directory
    local python
    local argument
    local config_value
    local output
    local operator_status=0
    local formatter_status=0
    local -a arguments

    arguments=()

    case "$operation" in
        version|health|status)
            ;;
        *)
            wrapper_error \
                INVALID_ARGUMENTS \
                "Unsupported wrapper command"
            return 2
            ;;
    esac

    while [ "$#" -gt 0 ]; do
        argument="$1"
        shift

        case "$argument" in
            --raw)
                raw=1
                ;;
            --help|-h)
                printf '%s\n' \
                    "Usage: park-${operation}.sh [--raw] [--config PATH]" \
                    "" \
                    "Read-only Dog Park maintenance command." \
                    "" \
                    "  Default        Formatted JSON" \
                    "  --raw          Compact JSON for automation" \
                    "  --config PATH  Alternate private configuration" \
                    "  --help         Display this help"
                return 0
                ;;
            --config)
                if [ "$#" -eq 0 ]; then
                    wrapper_error \
                        INVALID_ARGUMENTS \
                        "Missing configuration path"
                    return 2
                fi

                config_value="$1"
                shift

                case "$config_value" in
                    -*)
                        wrapper_error \
                            INVALID_ARGUMENTS \
                            "Invalid configuration path"
                        return 2
                        ;;
                esac

                arguments+=("--config" "$config_value")
                ;;
            --config=*)
                arguments+=("$argument")
                ;;
            *)
                wrapper_error \
                    INVALID_ARGUMENTS \
                    "Invalid wrapper arguments"
                return 2
                ;;
        esac
    done

    script_directory=$(
        CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" \
            && pwd -P
    ) || {
        wrapper_error \
            WRAPPER_PATH_ERROR \
            "Unable to locate operator directory"
        return 13
    }

    project_directory=$(
        CDPATH= cd -- "$script_directory/../.." \
            && pwd -P
    ) || {
        wrapper_error \
            WRAPPER_PATH_ERROR \
            "Unable to locate project directory"
        return 13
    }

    python="$project_directory/.venv/bin/python"

    if [ ! -f "$python" ] || [ ! -x "$python" ]; then
        wrapper_error \
            PYTHON_ENVIRONMENT_ERROR \
            "Project Python environment unavailable"
        return 13
    fi

    CDPATH= cd -- "$project_directory" || {
        wrapper_error \
            WRAPPER_PATH_ERROR \
            "Unable to enter project directory"
        return 13
    }

    # Automation receives the original compact JSON,
    # standard error and process exit code unchanged.

    if [ "$raw" -eq 1 ]; then
        exec "$python" -B -m utilities.macos.operator \
            "$operation" ${arguments[@]+"${arguments[@]}"}
    fi

    # Capture only stdout. Local operator errors remain
    # visible on stderr.

    output=$(
        "$python" -B -m utilities.macos.operator \
            "$operation" ${arguments[@]+"${arguments[@]}"}
    ) || operator_status=$?

    # Local operator failures normally have no stdout.
    # Do not invoke the JSON formatter in that case.

    if [ -z "$output" ]; then
        if [ "$operator_status" -ne 0 ]; then
            return "$operator_status"
        fi

        wrapper_error \
            JSON_FORMAT_ERROR \
            "Operator returned no JSON response"

        return 14
    fi

    # Use Python's standard library for JSON formatting.
    # Suppress raw formatter diagnostics.

    printf '%s\n' "$output" \
        | "$python" -B -m json.tool 2>/dev/null \
        || formatter_status=$?

    if [ "$formatter_status" -ne 0 ]; then
        if [ "$operator_status" -ne 0 ]; then
            return "$operator_status"
        fi

        wrapper_error \
            JSON_FORMAT_ERROR \
            "Unable to format operator response"

        return 14
    fi

    return "$operator_status"
}
