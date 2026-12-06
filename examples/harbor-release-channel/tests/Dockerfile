FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb
COPY test.sh score.cjs cases.json probe.cjs /tests/
COPY public/ /tests/public/
RUN chmod 0700 /tests && chmod 0755 /tests/test.sh
