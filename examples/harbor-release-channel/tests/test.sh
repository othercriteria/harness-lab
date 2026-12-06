#!/bin/sh
set -eu

# Harbor runs this in a fresh verifier container after stopping the agent.
# Keep the answer key, trusted runner and reward out of the probe user's reach.
umask 077
test "$(id -u)" = 0
chmod 0700 /tests /logs
mkdir -p /logs/verifier
# /logs itself guards the verifier tree inside the container. Harbor may
# collect its contents through a host mount owned by the controller user.
chmod 0755 /logs/verifier
/usr/bin/setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs \
  --bounding-set=-all --inh-caps=-all --ambient-caps=-all /bin/sh -ec '
    test "$(id -u)" = 65534
    test ! -r /tests/cases.json
    test ! -w /logs/verifier
    test -x /usr/bin/timeout
    test -x /usr/local/bin/node
  '
umask 022
exec /usr/local/bin/node /tests/score.cjs
