# Write a compressor

Terminal-Bench 2.1 supplies a C decompressor, its executable and 4,868 bytes of text. The deliverable is a binary file, `/app/data.comp`, of at most 2,500 bytes. The agent can inspect and exercise the decoder in its disposable workspace. Harbor transfers the candidate to a separate verifier that recompiles the original decoder and checks existence, decoded text and compressed size. This makes a short invalid stream distinguishable from a correct stream that misses the size target. [Pinned upstream task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/write-compressor)

The upstream oracle passed all three checks. An empty workspace failed all three. The scripted Worker transferred its six-byte marker, which passed existence and size and failed decompression. A fresh hosted reviewer received only the instruction, decoder source and original text. Its sealed generator produced 2,274 bytes and passed all three checks. An initial verifier rehearsal put the compiled decoder on a non-executable temporary mount. Replaying the same bytes on an executable verifier work directory resolved that setup failure.

The overlay uses the digest-pinned upstream image, supplies Python 3 for the Worker adapter, and installs the verifier dependencies during image construction. Both environments run offline. The verifier uses the fast init configuration. From the Lab dev shell, use a fresh bulk directory for preparation and the CPU controls.

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" write-compressor
```

[Harbor setup and GPU session instructions](README.md#set-up-a-task-by-name)
