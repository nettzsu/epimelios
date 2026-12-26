{ lib, python3Packages }:

python3Packages.buildPythonPackage {
  pname = "epimelios";
  inherit ((builtins.fromTOML (builtins.readFile ./pyproject.toml)).project) version;
  pyproject = true;
  build-system = [ python3Packages.uv-build ];
  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [
      ./src
      ./pyproject.toml
      ./README.md
      ./LICENSE
    ];
  };
  meta = {
    mainProgram = "epimelios";
    license = lib.licenses.asl20;
  };
}
