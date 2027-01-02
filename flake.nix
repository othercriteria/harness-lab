{
  description = "Local Harness Lab";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils, ... }:
    flake-utils.lib.eachSystem [ "x86_64-linux" ] (system:
      let
        pkgs = import nixpkgs { inherit system; };
        cudaPkgs = import nixpkgs { inherit system; config.allowUnfree = true; };
        workerRuntimeStore = import ./nix/worker-runtime-store.nix { inherit pkgs; };
        workerTestStore = import ./nix/worker-runtime-store.nix {
          inherit pkgs;
          extraRoots = with pkgs.python313Packages; [ hypothesis attrs sortedcontainers ];
        };
        devTools = {
          inherit (pkgs) poethepoet pre-commit ruff ty;
          inherit (pkgs.python313Packages) coverage;
        };
        pipPins = pkgs.lib.mapAttrsToList (name: tool: "${name}==${tool.version}") devTools;
        operatorTools = with pkgs; [
          python313 uv nodejs git curl jq ripgrep bubblewrap
          bashInteractive coreutils diffutils findutils gnugrep gnused patch
          util-linux procps time
        ];
        operatorEnv = {
          HARNESS_LAB_WORKER_RUNTIME_STORE = "${workerRuntimeStore}";
          HARNESS_LAB_WORKER_HYPOTHESIS_STORE = "${workerTestStore}";
          UV_PYTHON = "${pkgs.python313}/bin/python3.13";
          UV_PYTHON_PREFERENCE = "only-system";
          UV_PYTHON_DOWNLOADS = "never";
          LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [ pkgs.stdenv.cc.cc.lib pkgs.zlib ];
        };
        shellHook = builtins.readFile ./scripts/environment.sh;
      in {
        packages.operator = pkgs.writeShellApplication {
          name = "harness-lab-operator";
          runtimeInputs = operatorTools;
          runtimeEnv = operatorEnv // { HARNESS_LAB_SOURCE = "${self}"; };
          text = ''
            # Unlike the developer shell, the package has no workstation defaults.
            if [[ ''${1:-} != --help ]]; then
              : "''${LOCAL_HARNESS_ROOT:?Set LOCAL_HARNESS_ROOT}"
              : "''${BIG_MODELS_ROOT:?Set BIG_MODELS_ROOT}"
            fi
            ${shellHook}
            ${builtins.readFile ./nix/operator.sh}
          '';
        };
        packages.worker-runtime-store = workerRuntimeStore;
        packages.ladder-image-decoder = pkgs.python313Packages.pillow;
        packages.worker-hypothesis-store = workerTestStore;
        packages.inkling-llama-server = cudaPkgs.callPackage ./nix/inkling-llama-server.nix { };
        packages.qwen4-llama-server = cudaPkgs.callPackage ./nix/inkling-llama-server.nix {
          packageName = "qwen4-llama-server";
          release = "b13171";
          archiveHash = "sha256-zzIWrRDHWRUs7654/ZntBsNGOg++DKkNA6zyN89mZ0I=";
        };
        packages.nano-llama-server = cudaPkgs.callPackage ./nix/inkling-llama-server.nix {
          packageName = "nano-llama-server";
          release = "b13494";
          archiveHash = "sha256-YRiJSOJa6I+yIzTILeQe81WYEh9WLMzK4VqT8PkqW08=";
        };
        packages.lab-llama-server = cudaPkgs.callPackage ./nix/inkling-llama-server.nix {
          packageName = "lab-llama-server";
          release = "b13895";
          archiveHash = "sha256-H8ZMxb3B0kGs87b9fLgiLDX3seYIdVkF8L/PRE0RXZM=";
        };
        devShells.default =
          assert pkgs.lib.assertMsg
            (builtins.readFile ./requirements-dev.txt == pkgs.lib.concatLines pipPins)
            "Update requirements-dev.txt to match the locked Nix developer tools";
          pkgs.mkShell (operatorEnv // {
            packages = builtins.attrValues devTools ++ operatorTools ++ [ pkgs.opencode pkgs.aider-chat ];
            inherit shellHook;
          });
      });
}
