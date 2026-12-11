#!/usr/bin/env bash
# Runs ./gradlew with its arguments in the current directory, and tries again after a pause only when the
# failure was Maven Central (or another repository) refusing or dropping a download: HTTP 429 Too Many
# Requests while several pull requests build at once (runs 46566984615, 48457099471), a 5xx, or a reset
# connection. A compile error, a failing test or anything else fails at once, exactly as before.
# Gradle's own retries for a download are also made longer: up to 6 tries, starting 2 s apart and doubling.
# From the second try on, Maven Central is read through Google's public mirror of it
# (maven_central_mirror.init.gradle): its HTTP 429 lasted through three tries 90 s apart (run 48474200847).
# The plugin portal is read through the mirror too, since it only redirects to Maven Central for what it does
# not host (runs 48783501705, 48798624212: the 429 came back through plugins.gradle.org on every try).
set -uo pipefail
attempts=3
pause=${GRADLE_RETRY_PAUSE:-90}
log=$(mktemp)
mirror="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/maven_central_mirror.init.gradle"
for i in $(seq 1 "$attempts"); do
  init=()
  [ "$i" -gt 1 ] && init=(-I "$mirror")
  ./gradlew "${init[@]}" -Dorg.gradle.internal.repository.max.retries=6 -Dorg.gradle.internal.repository.initial.backoff=2000 "$@" 2>&1 | tee "$log"
  rc=${PIPESTATUS[0]}
  [ "$rc" -eq 0 ] && exit 0
  if ! grep -qE "status code (429|5[0-9][0-9]) from server|Connection reset|Read timed out|Connect timed out|Could not GET '" "$log"; then
    echo "gradle_retry: the build failed for a reason other than a download; not trying again"
    exit "$rc"
  fi
  [ "$i" -lt "$attempts" ] && { echo "gradle_retry: a repository refused or dropped a download; trying again in ${pause} s through the Maven Central mirror ($((i + 1)) of $attempts)"; sleep "$pause"; }
done
echo "gradle_retry: still failing after $attempts tries"
exit "$rc"
