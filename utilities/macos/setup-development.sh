#!/bin/bash

# Whitefish Dog Park
# Establish an isolated macOS development environment.
#
# Does not install system software, configure credentials,
# modify shell profiles or connect to the Raspberry Pi.

set -euo pipefail

mode="${1:---setup}"

if [[ $# -gt 1 ]]; then
    echo "Usage: $0 [--setup|--check|--help]"
    exit 2
fi

case "$mode" in
    --setup|--check)
        ;;
    --help|-h)
        echo "Usage: $0 [--setup|--check|--help]"
        echo
        echo "  --setup  Create a missing development environment"
        echo "           or validate an existing environment."
        echo "  --check  Validate without installing anything."
        echo
        echo "WAG_PYTHON311 may specify a Python 3.11 executable."
        exit 0
        ;;
    *)
        echo "ERROR: Unsupported setup mode"
        exit 2
        ;;
esac

script_directory="$(
    cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P
)"

repository_root="$(
    cd "$script_directory/../.." && pwd -P
)"

checker="$script_directory/check-prerequisites.sh"
venv_directory="$repository_root/.venv"
venv_python="$venv_directory/bin/python"

python_candidate="${WAG_PYTHON311:-python3.11}"

echo "=== Whitefish Dog Park ==="
echo "=== macOS Development Setup ==="
echo "Mode: $mode"

if [[ ! -x "$checker" ]]; then
    echo "STOP: Prerequisite checker unavailable"
    exit 1
fi

echo
echo "=== Bootstrap Prerequisites ==="

"$checker" --bootstrap

echo
echo "=== Virtual Environment ==="

if [[ -L "$venv_directory" ]]; then

    echo "STOP: Virtual environment directory is a symbolic link"
    exit 1

elif [[ -e "$venv_directory" ]]; then

    if [[ ! -d "$venv_directory" || \
          ! -f "$venv_directory/pyvenv.cfg" || \
          ! -x "$venv_python" ]]; then

        echo "STOP: Existing virtual environment is incomplete"
        echo "Existing files have been preserved."
        exit 1
    fi

    if ! "$venv_python" -B -c \
        'import sys; sys.exit(not (sys.version_info[:2] == (3, 11) and sys.prefix != sys.base_prefix))'
    then
        echo "STOP: Existing environment is not isolated Python 3.11"
        echo "Existing files have been preserved."
        exit 1
    fi

    echo "PASS: Existing Python 3.11 environment detected"
    echo "Existing packages will not be modified."

elif [[ "$mode" == "--check" ]]; then

    echo "STOP: Development environment has not been created"
    exit 1

else

    echo "Creating isolated Python 3.11 environment"

    mkdir "$venv_directory"

    if ! "$python_candidate" -B -m venv "$venv_directory"; then
        echo "FAIL: Virtual environment creation failed"
        echo "Incomplete environment preserved for inspection."
        exit 1
    fi

    echo
    echo "=== Install Development Dependencies ==="

    if ! "$venv_python" -B -m pip \
        --disable-pip-version-check \
        --require-virtualenv \
        install \
        --no-input \
        -r "$repository_root/requirements-dev.txt" \
        -r "$script_directory/requirements.txt"
    then
        echo "FAIL: Dependency installation failed"
        echo "Incomplete environment preserved for inspection."
        exit 1
    fi

    echo "PASS: Development dependencies installed"

fi

echo
echo "=== Development Prerequisites ==="

"$checker" --development

echo
echo "=== Automated Regression Tests ==="

cd "$repository_root"

"$venv_python" -B -m unittest discover -s tests -q

echo
echo "=== Development Setup Complete ==="
echo "RESULT: PASS"
echo
echo "Use .venv/bin/python for project development."
echo "Remote access and operational credentials are configured separately."
