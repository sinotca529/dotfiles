# VOICEPEAK の GUI を、日本語入力（fcitx5 の XIM）が使える状態で起動する。
# - fcitx5（pacman で入れる: fcitx5, fcitx5-mozc）が XIM サーバーとして登録されていなければ起動する（WSLg では Wayland を無効にしないとすぐ終了する）
# - VOICEPEAK は XIM で入力メソッドにつながるので XMODIFIERS を渡す
# - 両方のログは端末に出さず ~/.cache/vpgui/ に書く。VOICEPEAK は端末から切り離して起動する

voicepeak="${VOICEPEAK:-$HOME/Documents/VoicepeakDownloads/Voicepeak/voicepeak}"
logdir="${XDG_CACHE_HOME:-$HOME/.cache}/vpgui"
mkdir -p "$logdir"

if [ ! -x "$voicepeak" ]; then
  echo "vpgui: VOICEPEAK not found at $voicepeak (set \$VOICEPEAK)" >&2
  exit 1
fi

if ! command -v fcitx5 >/dev/null; then
  echo "vpgui: fcitx5 not found; install it with: sudo pacman -S fcitx5 fcitx5-mozc" >&2
  exit 1
fi

xim_ready() {
  xprop -root XIM_SERVERS 2>/dev/null | grep -q '@server=fcitx'
}

if ! xim_ready; then
  fcitx5 --disable=wayland -d >"$logdir/fcitx5.log" 2>&1
  for _ in $(seq 50); do
    xim_ready && break
    sleep 0.1
  done
  xim_ready || echo "vpgui: fcitx5 did not register an XIM server (see $logdir/fcitx5.log)" >&2
fi

XMODIFIERS=@im=fcitx setsid -f "$voicepeak" "$@" >"$logdir/voicepeak.log" 2>&1 </dev/null
