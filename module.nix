{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.services.epimelios;
  inherit (cfg) user uid workdir;
  owner = config.users.users.${user};
  hermes = config.services.hermes-agent or { };
  client = if cfg.kanban.enable then hermes.user or "hermes" else "hermes";
  hasHermes = hermes.enable or false && hermes.package ? hermesVenv;
  exchange = "${workdir}/.epimelios-reviews";
  interpreter = "${hermes.package.hermesVenv}/bin/python3";
  workerEnv = {
    inherit (config.systemd.services.hermes-agent.environment) HERMES_HOME;
    EPIMELIOS_HERMES_PYTHON = interpreter;
    HERDR_KANBAN_DIR = exchange;
  };
  runtime = "/run/user/${toString uid}";
  socket = "/run/epimelios/bridge.sock";
  manager = "user@${toString uid}.service";
  package = pkgs.callPackage ./package.nix { };
  python = pkgs.python3.withPackages (_: [ package ]);
  epimelios = pkgs.writeShellScriptBin "epimelios" ''
    export EPIMELIOS_UID=${toString uid}
    export EPIMELIOS_CWD=${lib.escapeShellArg workdir}
    export EPIMELIOS_HC=${pkgs.herdr-core}/bin/hc
    export EPIMELIOS_SOCKET=${socket}
    if [ "$UID" = "$EPIMELIOS_UID" ]; then
      export XDG_RUNTIME_DIR=${runtime}
    fi
    ${lib.optionalString (cfg.kanban.enable && hasHermes) ''
      if [ "$(${pkgs.coreutils}/bin/id -un)" = ${lib.escapeShellArg client} ]; then
        ${lib.concatStringsSep "\n" (
          lib.mapAttrsToList (
            key: value: ''if [ -z "''${${key}:-}" ]; then export ${key}=${lib.escapeShellArg value}; fi''
          ) workerEnv
        )}
      fi
    ''}
    exec ${python}/bin/python3 -I -m epimelios "$@"
  '';
in
{
  options.services.epimelios = {
    enable = lib.mkEnableOption "the epimelios bridge to herdr-core";
    kanban.enable = lib.mkEnableOption "the Hermes Kanban review worker on the herdr board";
    agents = lib.mkOption {
      type = lib.types.listOf (
        lib.types.enum [
          "agy"
          "codex"
          "opencode"
        ]
      );
      default = [ ];
      description = "Agent binaries to allow from the system profile. Leave empty to manage config.toml yourself.";
    };
    user = lib.mkOption {
      type = lib.types.str;
      description = "Login user who owns the herdr-core sessions.";
    };
    uid = lib.mkOption {
      type = lib.types.ints.positive;
      default =
        if owner.uid == null then
          throw "Set services.epimelios.uid to the output of `id -u ${user}`."
        else
          owner.uid;
      defaultText = lib.literalExpression "config.users.users.<user>.uid";
      description = "Session owner's numeric UID. Set this if NixOS assigns it dynamically.";
    };
    workdir = lib.mkOption {
      type = lib.types.strMatching "/.*";
      description = "Absolute path to the working directory for new sessions.";
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = !cfg.kanban.enable || hasHermes;
        message = "Enable services.hermes-agent with a package providing hermesVenv for epimelios Kanban.";
      }
      {
        assertion = !cfg.kanban.enable || cfg.agents != [ ];
        message = "Set services.epimelios.agents for the Kanban worker.";
      }
      {
        assertion = !cfg.kanban.enable || (client != user && client != "root");
        message = "Use a separate non-root Hermes account for the Kanban worker.";
      }
      {
        assertion = owner.uid == null || owner.uid == uid;
        message = "services.epimelios.uid must match the session owner's UID.";
      }
    ];
    environment.systemPackages = [ epimelios ];
    environment.etc."epimelios/config.toml" = lib.mkIf (cfg.agents != [ ]) {
      text = lib.generators.toINI { } {
        programs = lib.genAttrs cfg.agents (name: ''"/run/current-system/sw/bin/${name}"'');
      };
    };

    users.groups.epimelios.members = [ client ];

    systemd.services.epimelios-kanban = lib.mkIf (cfg.kanban.enable && hasHermes) {
      description = "Hermes Kanban review worker for the herdr board";
      wantedBy = [ "multi-user.target" ];
      wants = [ "epimelios.service" ];
      after = [ "epimelios.service" ];
      environment = workerEnv // {
        inherit (config.systemd.services.hermes-agent.environment) HOME;
        EPIMELIOS_MODE = "bridge";
      };
      serviceConfig = {
        User = client;
        SupplementaryGroups = [ "epimelios" ];
        ExecStart = "${epimelios}/bin/epimelios kanban --watch";
        Restart = "on-failure";
        RestartSec = "15s";
        NoNewPrivileges = true;
        UMask = "0077";
      };
    };

    systemd.services.epimelios = {
      description = "epimelios bridge to herdr-core";
      wantedBy = [ "multi-user.target" ];
      restartTriggers = lib.optional (
        cfg.agents != [ ]
      ) config.environment.etc."epimelios/config.toml".source;
      after = [ manager ];
      requires = [ manager ];
      # Only the owner needs write access to the project root.
      preStart = lib.optionalString cfg.kanban.enable ''
        dir=${lib.escapeShellArg exchange}
        if [ -L "$dir" ]; then
          echo "Refusing symlink: $dir" >&2
          exit 1
        fi
        if [ ! -d "$dir" ]; then
          client=$(${pkgs.coreutils}/bin/id -u -- ${lib.escapeShellArg client})
          ${pkgs.coreutils}/bin/mkdir -m 0700 -- "$dir" || exit 1
          if ! ${pkgs.acl}/bin/setfacl --set \
            "u::rwx,u:$client:rwx,g::---,o::---,d:u::rwx,d:u:$client:rwx,d:u:${toString uid}:rwx,d:g::---,d:o::---" -- "$dir"; then
            ${pkgs.coreutils}/bin/rmdir -- "$dir" || true
            exit 1
          fi
        fi
      '';
      environment = {
        HOME = owner.home;
        XDG_RUNTIME_DIR = runtime;
        DBUS_SESSION_BUS_ADDRESS = "unix:path=${runtime}/bus";
        PATH = lib.mkForce "/run/current-system/sw/bin:/bin";
      };
      serviceConfig = {
        User = user;
        Group = "epimelios";
        RuntimeDirectory = "epimelios";
        RuntimeDirectoryMode = "0750";
        ExecStart = "${epimelios}/bin/epimelios serve";
        Restart = "on-failure";
        RestartSec = 2;
        NoNewPrivileges = true;
        UMask = "0077";
      };
    };
  };
}
