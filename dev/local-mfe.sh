#!/usr/bin/env bash
# Rebuild the Learning MFE of an existing local Tutor stack with this plugin checkout,
# then swap the stack's MFE image. Only the Learning bundle of the current MFE image changes.
# The stack's LMS serves QHUB_ASSISTANT_URL to Learning at runtime, so the URL is not in the image.
# Usage: dev/local-mfe.sh [STACK_DIR]   (default: ~/Projects/quantum-hub-curriculum)
set -euo pipefail

PLUGIN=$(cd "$(dirname "$0")/.." && pwd)
STACK=$(cd "${1:-$HOME/Projects/quantum-hub-curriculum}" && pwd)
WORK=$PLUGIN/.dev/local-mfe
# The browser calls the assistant directly; the default is the mock from dev/server.py.
ASSISTANT_URL=${QHUB_ASSISTANT_URL:-http://127.0.0.1:8765/api/}
export TUTOR_PLUGINS_ROOT=$STACK/stack/tutor-plugins
# Both use the stack's pins plus this plugin from $WORK/venv; the stack's own venv lacks the plugin.
stack_tutor() { TUTOR_ROOT=$STACK/.tutor "$WORK/venv/bin/tutor" "$@"; }
build_tutor() { TUTOR_ROOT=$WORK/root "$WORK/venv/bin/tutor" "$@"; }
mkdir -p "$WORK"

echo "1/5 venv: stack pins + plugin wheel (--no-deps keeps the stack's Tutor versions)"
rm -rf "$WORK/wheel"
uv build --wheel -q -o "$WORK/wheel" "$PLUGIN"
[[ -x $WORK/venv/bin/python ]] || uv venv -q --managed-python -p 3.14 "$WORK/venv"
uv export -q --project "$STACK/stack" --locked --no-hashes --no-emit-project > "$WORK/requirements.txt"
uv pip install -q -p "$WORK/venv/bin/python" -r "$WORK/requirements.txt"
uv pip install -q -p "$WORK/venv/bin/python" --no-deps --reinstall "$WORK"/wheel/*.whl

echo "2/5 render: stack config without the MFE override (the required URL stays out of the image)"
rm -rf "$WORK/root"; mkdir -p "$WORK/root"
grep -v '^MFE_DOCKER_IMAGE:' "$STACK/.tutor/config.yml" > "$WORK/root/config.yml"
chmod 600 "$WORK/root/config.yml"
build_tutor plugins enable qhub-assistant > /dev/null
build_tutor config save --set "QHUB_ASSISTANT_URL=$ASSISTANT_URL" > /dev/null
CONTEXT=$WORK/root/env/plugins/mfe/build/mfe
# ponytail: the tag hashes the whole rendered build context, so equal inputs give the same tag.
TAG=$(cd "$CONTEXT" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-12)
BASE_NAME=$(build_tutor config printvalue MFE_DOCKER_IMAGE)
BASE=$(docker image inspect --format '{{index .RepoDigests 0}}' "$BASE_NAME")
IMAGE=qhub-mfe-assistant-test:$TAG

# Even a fully cached build gets a new image ID, so build each tag once and keep it fixed.
if docker image inspect "$IMAGE" > /dev/null 2>&1; then
  echo "3-4/5 $IMAGE exists, same inputs: skip build"
else
  echo "3/5 build Learning ($TAG)"
  docker buildx build --builder default -q --target learning-prod -t "qhub-learning-assistant-build:$TAG" "$CONTEXT" > /dev/null
  copies=$(docker run --rm --entrypoint sh "qhub-learning-assistant-build:$TAG" -c \
    'find /openedx/app/node_modules -path "*/react-intl/package.json" | wc -l')
  [[ $copies == 1 ]] || { echo "error: $copies copies of react-intl in the bundle" >&2; exit 1; }

  echo "4/5 image $IMAGE from $BASE"
  printf 'FROM %s\nRUN rm -rf /openedx/dist/learning\nCOPY --from=qhub-learning-assistant-build:%s /openedx/app/dist /openedx/dist/learning\n' \
    "$BASE" "$TAG" | docker build -q -t "$IMAGE" - > /dev/null
fi

echo "5/5 swap the stack MFE; the stack LMS serves the assistant URL"
stack_tutor plugins enable qhub-assistant > /dev/null
stack_tutor config save --set "MFE_DOCKER_IMAGE=$IMAGE" --set "QHUB_ASSISTANT_URL=$ASSISTANT_URL" > /dev/null
stack_tutor local dc up -d --force-recreate mfe lms > /dev/null 2>&1
running=$(docker inspect -f '{{.Image}}' "$(docker ps -q --filter label=com.docker.compose.project=tutor_local --filter label=com.docker.compose.service=mfe)")
[[ $running == "$(docker image inspect -f '{{.Id}}' "$IMAGE")" ]] || { echo "error: mfe does not run $IMAGE" >&2; exit 1; }
echo "MFE: $IMAGE"
echo "LMS: QHUB_ASSISTANT_URL=$ASSISTANT_URL (browsers may keep the previous value up to 5 minutes)"
T="TUTOR_ROOT=$STACK/.tutor TUTOR_PLUGINS_ROOT=$TUTOR_PLUGINS_ROOT $WORK/venv/bin/tutor"
echo "Rollback: $T plugins disable qhub-assistant && $T config save --unset MFE_DOCKER_IMAGE --unset QHUB_ASSISTANT_URL && $T local dc up -d --force-recreate mfe lms"
