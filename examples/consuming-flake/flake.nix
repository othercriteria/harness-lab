{
  description = "Consume Harness Lab on x86-64 Linux";

  inputs.lab.url = "github:othercriteria/harness-lab/9360e79768a91c55ee372ae3d6a1c57cb86b6029";

  outputs = { lab, ... }:
    let
      system = "x86_64-linux";
      pkgs = lab.inputs.nixpkgs.legacyPackages.${system};
    in {
      # Separate entries preserve packages that install the same executable.
      packages.${system}.lab = pkgs.linkFarm "harness-lab-tools" lab.packages.${system};
      devShells.${system}.lab = lab.devShells.${system}.default.overrideAttrs (_: {
        HARNESS_LAB_SOURCE = "${lab}";
      });
    };
}
