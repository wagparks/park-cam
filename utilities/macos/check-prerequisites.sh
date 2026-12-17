#!/bin/bash

# Whitefish Dog Park
# Read-only macOS development prerequisite checker.
#
# Usage:
#   check-prerequisites.sh --bootstrap
#   check-prerequisites.sh --development
#
# Does not install software, modify configuration,
# connect to remote systems or access credentials.

set -euo pipefail

mode="${1:---development}"

if [[ $# -gt 1 ]]; then
    echo "Usage: $0 [--bootstrap|--development]"
    exit 2
fi

case "$mode" in
    --bootstrap|--development)
        ;;
    --help|-h)
        echo "Usage: $0 [--bootstrap|--development]"
        echo "  --bootstrap    Check base development prerequisites"
        echo "  --development  Check complete development environment"
        exit 0
        ;;
    *)
        echo "ERROR: Unsupported prerequisite check mode"
        exit 2
        ;;
esac

script_directory="$(
    cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P
)"

repository_root="$(
    cd "$script_directory/../.." && pwd -P
)"

passes=0
failures=0
warnings=0

pass() {
    printf 'PASS: %s\n' "$1"
    passes=$((passes + 1))
}

fail() {
    printf 'FAIL: %s\n' "$1"
    failures=$((failures + 1))
}

warn() {
    printf 'WARN: %s\n' "$1"
    warnings=$((warnings + 1))
}

echo "=== Whitefish Dog Park ==="
echo "=== macOS Prerequisite Checker ==="
echo "Mode: $mode"
echo

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "FAIL: This utility requires macOS"
    exit 1
fi

pass "macOS platform"

echo "macOS version: $(sw_vers -productVersion)"
echo "Architecture: $(uname -m)"

case "$(uname -m)" in
    arm64|x86_64)
        pass "Recognized Mac architecture"
        ;;
    *)
        fail "Unsupported processor architecture"
        ;;
esac

echo
echo "=== Required System Tools ==="

for tool in git ssh bash; do
    if command -v "$tool" >/dev/null 2>&1; then
        pass "$tool available"
    else
        fail "$tool unavailable"
    fi
done

if command -v git >/dev/null 2>&1; then
    if git --version; then
        pass "Git executable operational"
    else
        fail "Git executable unavailable"
    fi

    if git -C "$repository_root" \
        rev-parse --is-inside-work-tree \
        >/dev/null 2>&1; then

        pass "Git working tree available"
    else
        fail "Repository is not a Git working tree"
    fi
fi

if command -v ssh >/dev/null 2>&1; then
    if ssh -V 2>&1; then
        pass "OpenSSH executable operational"
    else
        fail "OpenSSH executable unavailable"
    fi
fi

echo
echo "=== Python 3.11 ==="

python_candidate="${WAG_PYTHON311:-python3.11}"
python_ready=0

if command -v "$python_candidate" >/dev/null 2>&1; then

    if "$python_candidate" -B -c \
        'import sys; sys.exit(sys.version_info[:2] != (3, 11))'
    then
        pass "Python 3.11 interpreter available"
        "$python_candidate" --version
        python_ready=1
    else
        fail "Selected interpreter is not Python 3.11"
    fi

else
    fail "Python 3.11 interpreter not found"
    echo "Suggested installation: brew install python@3.11"
    echo "Alternatively set WAG_PYTHON311 to its executable path."
fi

if [[ "$python_ready" -eq 1 ]]; then

    if "$python_candidate" -B -c \
        'import venv, ssl, fcntl, unittest, json, pathlib, subprocess, ensurepip'
    then
        pass "Required Python standard library modules"
    else
        fail "Required Python standard library modules unavailable"
    fi

fi

echo
echo "=== Repository Requirements ==="

for file_name in \
    requirements.txt \
    requirements-dev.txt \
    utilities/macos/requirements.txt \
    utilities/raspberrypi/requirements.txt
do
    if [[ -f "$repository_root/$file_name" && \
          -r "$repository_root/$file_name" ]]; then
        pass "$file_name available"
    else
        fail "$file_name missing or unreadable"
    fi
done

if [[ "$mode" == "--development" ]]; then

    echo
    echo "=== Project Virtual Environment ==="

    venv_python="$repository_root/.venv/bin/python"

    if [[ -x "$venv_python" ]]; then

        pass "Project virtual environment executable"

        if "$venv_python" -B -c \
            'import sys; sys.exit(not (sys.version_info[:2] == (3, 11) and sys.prefix != sys.base_prefix))'
        then
            pass "Project uses isolated Python 3.11"
        else
            fail "Invalid project Python virtual environment"
        fi

        if "$venv_python" -B - \
            "$repository_root/requirements.txt" <<'PY'
from importlib.metadata import version
from pathlib import Path
import re
import sys

expected = {}

for line in Path(sys.argv[1]).read_text(
    encoding="utf-8"
).splitlines():

    line = line.split("#", 1)[0].strip()

    if not line:
        continue

    match = re.fullmatch(
        r"([A-Za-z0-9_.-]+)==([^\\s;]+)",
        line
    )

    if match is None:
        print("Unsupported application requirement format")
        sys.exit(1)

    package, required = match.groups()

    normalized = re.sub(
        r"[-_.]+", "-", package
    ).lower()

    if normalized in expected:
        print("Duplicate application requirement")
        sys.exit(1)

    expected[normalized] = required

if not expected:
    print("No application requirements declared")
    sys.exit(1)

valid = True

for package, required in expected.items():
    try:
        installed = version(package)
    except Exception:
        installed = "NOT INSTALLED"

    print(f"{package}: {installed}; required: {required}")

    if installed != required:
        valid = False

sys.exit(0 if valid else 1)
PY
        then
            pass "Required application dependency versions"
        else
            fail "Application dependency version mismatch"
        fi

        if "$venv_python" -B -c \
            'import boto3, PIL.Image, requests'
        then
            pass "Application dependency imports"
        else
            fail "Application dependency import failure"
        fi

        if "$venv_python" -B -m pip \
            --disable-pip-version-check check
        then
            pass "Python dependency consistency"
        else
            fail "Python dependency consistency"
        fi

    else
        fail "Project virtual environment not established"
    fi

fi

echo
echo "=== Optional Development Tools ==="

if command -v brew >/dev/null 2>&1; then
    pass "Homebrew available"
else
    warn "Homebrew unavailable; alternative installation supported"
fi

if xcode-select -p >/dev/null 2>&1; then
    pass "Apple developer tools available"
else
    warn "Apple developer tools not detected"
fi

if command -v tailscale >/dev/null 2>&1 || \
    [[ -d /Applications/Tailscale.app ]] || \
    [[ -d "$HOME/Applications/Tailscale.app" ]]; then

    pass "Tailscale installation detected"
else
    warn "Tailscale not detected; needed for remote park access"
fi

if command -v code >/dev/null 2>&1 || \
    [[ -d "/Applications/Visual Studio Code.app" ]] || \
    [[ -d "$HOME/Applications/Visual Studio Code.app" ]]; then

    pass "Visual Studio Code detected"
else
    warn "Visual Studio Code not detected; editor is optional"
fi

echo
echo "=== Prerequisite Summary ==="
echo "Passed:   $passes"
echo "Failed:   $failures"
echo "Warnings: $warnings"

echo
echo "Remote authorization and connectivity were not tested."

if [[ "$failures" -ne 0 ]]; then
    echo "RESULT: FAIL"
    exit 1
fi

echo "RESULT: PASS"
exit 0
