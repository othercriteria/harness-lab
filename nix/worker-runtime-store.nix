{ pkgs, extraRoots ? [ ] }:

# Match the Nix tools used by the standard Python Worker in this shell.
# Runtime checks the complete directory listing before choosing this view.
let
  closure = pkgs.closureInfo {
    rootPaths = map pkgs.lib.getBin (with pkgs; [
      bashInteractive coreutils diffutils findutils git gnugrep gnused patch python313
    ]) ++ extraRoots;
  };
in
pkgs.runCommand "harness-lab-worker-runtime-store" { } ''
  mkdir "$out"
  while IFS= read -r member; do
    cp -a --no-preserve=ownership --reflink=auto "$member" "$out/"
  done < "${closure}/store-paths"
''
