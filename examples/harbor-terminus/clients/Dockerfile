FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf
COPY rlm/requirements.txt /requirements.txt
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r /requirements.txt
COPY o1/cli /usr/local/bin/oc1
COPY o2/cli /usr/local/bin/oc2
ENV HOME=/tmp/home XDG_CACHE_HOME=/tmp/cache LITELLM_LOCAL_MODEL_COST_MAP=True DSPY_CACHEDIR=/tmp/dspy OPENBLAS_NUM_THREADS=1
USER 65534:65534
WORKDIR /tmp
