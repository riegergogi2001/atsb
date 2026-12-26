# Used by build_remote.sh: configuration, file transfer and remote build.
# Sourced, not executed. Needs OUT (results) and S (folder of sources to send).

# Reads the configuration. ise_folder then names the work folder of the build.
ise_config() {
    cfg="$(dirname "$0")/local.env"
    # Variables of the environment win over the file.
    for v in ISE_HOST ISE_KEY ISE_DIR ISE_LICENSE ISE_SETTINGS BOX FIRMWARE; do eval "env_$v=\${$v:-}"; done
    [ -f "$cfg" ] && . "$cfg"
    for v in ISE_HOST ISE_KEY ISE_DIR ISE_LICENSE ISE_SETTINGS BOX FIRMWARE; do
        eval "[ -n \"\$env_$v\" ] && $v=\$env_$v || :"
    done
    : "${ISE_HOST:?set ISE_HOST (user@host), see toolchains/xilinx-ise/local.env.example}"
    SSH_OPTS="-o BatchMode=yes -o ConnectTimeout=8"
    [ -z "${ISE_KEY:-}" ] || SSH_OPTS="-i $ISE_KEY -o IdentitiesOnly=yes $SSH_OPTS"
}

# ise_folder <name>: each build has a folder of its own in ISE_DIR, the only one that it deletes.
ise_folder() { ISE_FOLDER=$1; }

# ise_build <result files...>: send $S, build there, bring back the files that exist.
ise_build() {
    remote=${ISE_DIR:-atsb}/$ISE_FOLDER         # from the home folder of the account by default
    case "$remote" in *\\*|*\'*) echo "ISE_DIR: a path of the Linux computer" >&2; exit 2 ;; esac
    set_vars=""
    [ -z "${ISE_LICENSE:-}" ] || set_vars="XILINXD_LICENSE_FILE='$ISE_LICENSE' "
    [ -z "${ISE_SETTINGS:-}" ] || set_vars="${set_vars}ISE_SETTINGS='$ISE_SETTINGS' "
    [ -z "${PAR_SEED:-}" ] || set_vars="${set_vars}PAR_SEED=$PAR_SEED "
    ssh $SSH_OPTS "$ISE_HOST" "rm -rf '$remote' && mkdir -p '$remote'"
    scp -q $SSH_OPTS "$S"/* "$ISE_HOST:$remote/"
    ssh $SSH_OPTS "$ISE_HOST" "${set_vars}sh '$remote/build.sh' '$remote'" | tee "$OUT"/build.txt
    for f in "$@"; do scp -q $SSH_OPTS "$ISE_HOST:$remote/$f" "$OUT"/ 2>/dev/null || true; done
    grep -q BUILD_OK "$OUT"/build.txt
}
