FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb
WORKDIR /workspace
COPY public/ /workspace/
RUN chmod 0777 /workspace \
    && chmod 0755 /workspace/tests \
    && chmod 0644 /workspace/task.md /workspace/tests/public.cjs \
    && chmod 0666 /workspace/current-release.cjs
