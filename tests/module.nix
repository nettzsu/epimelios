{ nixpkgs, system }:
let
  pkgs = nixpkgs.legacyPackages.${system};
  evaluate = settings: evaluateWith [ ] settings;
  evaluateWith =
    extra: settings:
    (nixpkgs.lib.nixosSystem {
      inherit system;
      modules = extra ++ [
        ../module.nix
        {
          system.stateVersion = "25.11";
          users.users.owner = {
            isNormalUser = true;
            uid = 1234;
          };
          services.epimelios = {
            enable = true;
            user = "owner";
            workdir = "/srv/test project";
          }
          // settings;
        }
      ];
    }).config;
  withKanban = {
    agents = [ "agy" ];
    kanban.enable = true;
  };
  missing = evaluate withKanban;
  host = evaluateWith [
    ({ lib, ... }: {
      options.services.hermes-agent = lib.mkOption { type = lib.types.attrs; };
      config.services.hermes-agent = {
        enable = true;
        package.hermesVenv = "/opt/hermes";
        user = "hermes";
      };
      config.systemd.services.hermes-agent.environment = {
        HOME = "/srv/hermes";
        HERMES_HOME = "/srv/hermes/profile";
        SECRET = "not for the worker";
      };
    })
  ] withKanban;
  worker = host.systemd.services.epimelios-kanban;
  defaults = evaluate { };
  prepare = pkgs.writeShellScript "prepare-exchange" (
    builtins.replaceStrings
      [ "/srv/test project" "${pkgs.coreutils}/bin/id" "${pkgs.acl}/bin/setfacl" ]
      [ "test project" "mock_id" "test_acl" ]
      host.systemd.services.epimelios.preStart
  );
  bridge = evaluate {
    agents = [
      "codex"
      "opencode"
    ];
  };
  grants = builtins.fromTOML bridge.environment.etc."epimelios/config.toml".text;
in
assert !(defaults.environment.etc ? "epimelios/config.toml");
assert !(bridge.systemd.services ? epimelios-kanban);
assert
  grants.programs == {
    codex = "/run/current-system/sw/bin/codex";
    opencode = "/run/current-system/sw/bin/opencode";
  };
assert
  !(builtins.tryEval (builtins.head (evaluate { agents = [ "unknown" ]; }).services.epimelios.agents))
  .success;
assert builtins.any (
  a: !a.assertion && nixpkgs.lib.hasInfix "services.hermes-agent" a.message
) missing.assertions;
assert nixpkgs.lib.hasInfix "setfacl" host.systemd.services.epimelios.preStart;
assert !(nixpkgs.lib.hasInfix "setfacl" defaults.systemd.services.epimelios.preStart);
assert worker.serviceConfig.User == "hermes";
assert worker.serviceConfig.SupplementaryGroups == [ "epimelios" ];
assert worker.environment.HERMES_HOME == "/srv/hermes/profile";
assert worker.environment.EPIMELIOS_HERMES_PYTHON == "/opt/hermes/bin/python3";
assert worker.environment.HERDR_KANBAN_DIR == "/srv/test project/.epimelios-reviews";
assert !(worker.environment ? SECRET);
assert nixpkgs.lib.hasSuffix "/bin/epimelios kanban --watch" worker.serviceConfig.ExecStart;
assert builtins.elem "multi-user.target" worker.wantedBy;
pkgs.runCommand "epimelios-module-check" { } ''
  mkdir 'test project'
  dir='test project/.epimelios-reviews'
  mock_id() { echo 996; }
  test_acl() { test -f allow && touch applied; }
  export -f mock_id test_acl
  if bash -e ${prepare}; then exit 1; fi
  test ! -e "$dir"
  touch allow
  bash -e ${prepare}
  test -d "$dir"
  test -f applied
  rm applied
  bash -e ${prepare}
  test ! -e applied
  touch "$out"
''
