{ pkgs, ... }:

# VOICEPEAK (音声合成ソフト) を CLI から使うためのコマンド。
# VOICEPEAK 本体はライセンス付きの配布物なので Nix では管理しない。
# 既定の場所 (~/Documents/VoicepeakDownloads/Voicepeak/voicepeak) は $VOICEPEAK で変更できる。
# 本体がない環境では、実行時にその旨を表示して終了する。
let
  vpsay = pkgs.writers.writePython3Bin "vpsay" {
    # E501: 行の長さ。E203: スライスの ":" 前の空白 (black の書式と衝突する)。
    flakeIgnore = [ "E501" "E203" ];
  } (builtins.readFile ./vpsay.py);
in
{
  home.packages = [
    vpsay
    (pkgs.writeShellApplication {
      name = "mocasay";
      runtimeInputs = [ vpsay ];
      text = ''exec vpsay -n "Miyamai Moca" "$@"'';
    })
    # GUI を日本語入力（fcitx5 の XIM）付きで起動する。
    # fcitx5 は GUI アプリなので、他の GUI アプリと同じく pacman で入れる（Nix の GUI アプリは NixOS 外で GL ドライバを見つけられない）。
    (pkgs.writeShellApplication {
      name = "vpgui";
      runtimeInputs = [ pkgs.xorg.xprop pkgs.util-linux pkgs.coreutils pkgs.gnugrep ];
      text = builtins.readFile ./vpgui.sh;
    })
    # アクセント候補を聞き比べて辞書登録する。
    (pkgs.writers.writePython3Bin "vpaccent" {
      flakeIgnore = [ "E501" "E203" ];
    } (builtins.replaceStrings [ "@vpsay@" ] [ "${vpsay}/bin/vpsay" ] (builtins.readFile ./vpaccent.py)))
  ];
}
