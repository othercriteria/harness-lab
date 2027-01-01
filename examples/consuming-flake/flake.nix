{
  description = "Consume Harness Lab on x86-64 Linux";

  inputs.lab.url = "github:othercriteria/harness-lab/6aa6390c463329050b58b581dc3d36ce99f51556";

  outputs = { lab, ... }:
    let
      system = "x86_64-linux";
      pkgs = lab.inputs.nixpkgs.legacyPackages.${system};
      packages = lab.packages.${system};
    in {
      packages.${system} = {
        inherit (packages) operator;
        # Keep the servers in separate directories and out of the CPU-only path.
        lab-tools = pkgs.linkFarm "harness-lab-tools"
          (builtins.removeAttrs packages [ "operator" ]);
      };
    };
}
