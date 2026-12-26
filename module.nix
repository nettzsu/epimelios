{
  user,
  uid,
  workdir,
}:
{
  config,
  lib,
  pkgs,
  ...
}:

let
  runtime = "/run/user/${toString uid}";
  manager = "user@${toString uid}.service";
  python = pkgs.python3.withPackages (ps: [
    (ps.buildPythonPackage {
      pname = "talaria";
      inherit ((builtins.fromTOML (builtins.readFile ./pyproject.toml)).project) version;
      pyproject = true;
      build-system = [ ps.uv-build ];
      src = lib.fileset.toSource {
        root = ./.;
        fileset = lib.fileset.unions [
          ./src
          ./pyproject.toml
          ./README.md
        ];
      };
    })
  ]);
  talaria = pkgs.writeShellScriptBin "talaria" ''
    export TALARIA_UID=${toString uid}
    export TALARIA_CWD=${lib.escapeShellArg workdir}
    export TALARIA_HC=${pkgs.herdr-core}/bin/hc
    exec ${python}/bin/python3 -I -m talaria "$@"
  '';
in
{
  environment.systemPackages = [ talaria ];

  systemd.sockets.talaria = {
    wantedBy = [ "sockets.target" ];
    socketConfig = {
      ListenStream = "/run/talaria.sock";
      SocketGroup = "hermes";
      SocketMode = "0660";
      Accept = true;
      MaxConnections = 4;
      RemoveOnStop = true;
    };
  };

  systemd.services."talaria@" = {
    after = [ manager ];
    requires = [ manager ];
    environment = {
      HOME = config.users.users.${user}.home;
      XDG_RUNTIME_DIR = runtime;
      DBUS_SESSION_BUS_ADDRESS = "unix:path=${runtime}/bus";
      PATH = lib.mkForce "/run/current-system/sw/bin:/bin";
    };
    serviceConfig = {
      User = user;
      ExecStart = "${talaria}/bin/talaria --serve";
      StandardInput = "socket";
      StandardOutput = "socket";
      StandardError = "journal";
      RuntimeMaxSec = 80;
      NoNewPrivileges = true;
      UMask = "0077";
    };
  };
}
