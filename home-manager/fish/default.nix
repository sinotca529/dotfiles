{ ... }:

{
  programs.fish = {
    enable = true;

    # 対話シェルのときだけ実行。
    interactiveShellInit = ''
      fish_config theme choose tomorrow-night-bright
      activate_tmux
    '';

    shellAbbrs = {
      gc = "git commit";
      lg = "lazygit";
      mv = "mv -i";
      nv = "nvim";
      tmux = "tmux -u";
      v = "vim";
      xo = "xdg-open";
    };

    functions = {
      fish_greeting = "";
      fish_title = "";
      # WSL は起動時に、systemd のユーザーセッション用の見えないログインシェル
      # (login -f、TERM=dumb)も立ち上げる。そこから tmux サーバが起動すると、
      # サーバの PATH に Windows 側が入らず win32yank.exe などが見つからなくなる。
      # https://github.com/microsoft/WSL/blob/master/doc/docs/technical-documentation/systemd.md
      activate_tmux = ''
        if test -z "$TMUX$ZELLIJ$VIM" -a "$TERM" != dumb
          if test -n "$(tmux list-sessions 2>/dev/null | grep -v attached)"
            tmux -u a
          else
            tmux -u
          end
        end
      '';
    };
  };
}
