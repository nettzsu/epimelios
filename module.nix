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
  runtime = "/run/user/${toString uid}";
  manager = "user@${toString uid}.service";
  package = pkgs.callPackage ./package.nix { };
  python = pkgs.python3.withPackages (_: [ package ]);
  epimelios = pkgs.writeShellScriptBin "epimelios" ''
    export EPIMELIOS_UID=${toString uid}
    export EPIMELIOS_CWD=${lib.escapeShellArg workdir}
    export EPIMELIOS_HC=${pkgs.herdr-core}/bin/hc
    exec ${python}/bin/python3 -I -m epimelios "$@"
  '';
in
{
  options.services.epimelios = {
    enable = lib.mkEnableOption "the epimelios bridge to herdr-core";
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
        assertion = owner.uid == null || owner.uid == uid;
        message = "services.epimelios.uid must match the session owner's UID.";
      }
    ];
    environment.systemPackages = [ epimelios ];

    systemd.sockets.epimelios = {
      wantedBy = [ "sockets.target" ];
      socketConfig = {
        ListenStream = "/run/epimelios.sock";
        SocketGroup = "hermes";
        SocketMode = "0660";
        Accept = true;
        MaxConnections = 4;
        RemoveOnStop = true;
      };
    };

    systemd.services."epimelios@" = {
      after = [ manager ];
      requires = [ manager ];
      environment = {
        HOME = owner.home;
        XDG_RUNTIME_DIR = runtime;
        DBUS_SESSION_BUS_ADDRESS = "unix:path=${runtime}/bus";
        PATH = lib.mkForce "/run/current-system/sw/bin:/bin";
      };
      serviceConfig = {
        User = user;
        ExecStart = "${epimelios}/bin/epimelios --serve";
        StandardInput = "socket";
        StandardOutput = "socket";
        StandardError = "journal";
        RuntimeMaxSec = 80;
        NoNewPrivileges = true;
        UMask = "0077";
      };
    };
  };
}
