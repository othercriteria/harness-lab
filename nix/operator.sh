# Used by writeShellApplication with the same runtime pins as the development shell.
if [[ ${1:-} == --help ]]; then
  echo 'Usage: harness-lab-operator [COMMAND [ARG...]]'
  echo 'Set LOCAL_HARNESS_ROOT and BIG_MODELS_ROOT to absolute paths.'
  echo 'Commands run in a private installation for this pin. Omit COMMAND for Bash.'
  echo 'First setup: harness-lab-operator python scripts/lab.py setup'
  echo "Source: $HARNESS_LAB_SOURCE"
  exit 0
fi

# Never run setup or trusted operator code from a shared writable directory.
umask 077
unset VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
operator_package=$(dirname "$(dirname "$(realpath "$0")")")
export HARNESS_LAB_OPERATOR="$operator_package"
operator_dir=$(python3 -IBS "$HARNESS_LAB_SOURCE/nix/operator.py")
cd "$operator_dir"
if (( $# == 0 )); then
  exec bash --noprofile --norc
fi
exec "$@"
