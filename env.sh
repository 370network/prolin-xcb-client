#load commands
if [ -z "${PAXPATH:-}" ]; then
	PAXPATH="$(pwd)"
fi

if [ -z "${env_xcb:-}" ]; then
	env_xcb="paxclient"
fi

env_xcb_args=""
if [ -f bin/activate ]; then
	. ./bin/activate
fi

paxreconfigure() {
	echo   "[*] Please enter an address for the device. You can use one of the following examples:"
	echo   "      - IP address (the port :5555 is optional): '10.3.70.21:5555'"
	echo   "      - Device hostname (if supported by network): 's920-370NETWR'"
	echo   "      - USB serial port: '/dev/tty...' on Linux"
	echo   "                         '/dev/cu.usbmodem...' on macOS"
	echo   "                         'COM...' on Windows"
	echo   ""
	echo   "    You can reconfigure the address with the 'paxreconfigure' command at any time."
	printf "[?] Enter device address: "
	read addr

	case "$addr" in
		/dev/* | COM[0-9]* | com[0-9]*)
			echo "unset PAX_CLIENT_IP" > $PAXPATH/.xcb_config
			echo "export PAX_CLIENT_SERIAL=\"$addr\"" >> $PAXPATH/.xcb_config
			;;
		*)
			echo "unset PAX_CLIENT_SERIAL" > $PAXPATH/.xcb_config
			echo "export PAX_CLIENT_IP=\"$addr\"" >> $PAXPATH/.xcb_config
			;;
	esac
	
	. $PAXPATH/.xcb_config
}

paxpush() {
	if [ "$#" -lt 2 ]; then
		echo "[!] usage: paxpush <local source 1> <local source 2> .. <device destination>"
		return
	fi

	$env_xcb $env_xcb_args push $@
}

paxpull() {
	if [ "$#" -lt 1 ]; then
		echo "[*] usage: paxpull <pax source> [optional: local destination]"
		return
	fi

	$env_xcb $env_xcb_args pull $1 $2
}

paxls() {
	if [ "$#" -lt 1 ]; then
		echo "[*] usage: paxls <pax directory>"
		return
	fi

	$env_xcb $env_xcb_args ls $1
}

paxdeployssh() {
		local pubkey_file="$1"
		local tmp_auth="authorized_keys"

		$env_xcb pull /data/app/MAINAPP/.ssh/authorized_keys

		if [ ! -f "$tmp_auth" ]; then
				touch "$tmp_auth"
		fi

		if [ -n "$pubkey_file" ]; then
				if [ ! -f "$pubkey_file" ]; then
						echo "error: file not found: $pubkey_file"
						return 1
				fi

				cat "$pubkey_file" >> "$tmp_auth"
				echo "appended: $pubkey_file"
		else
				local found=0
				local f

				for f in "$HOME"/.ssh/*.pub; do
						if [ ! -e "$f" ]; then
								continue
						fi

						cat "$f" >> "$tmp_auth"
						echo "appended: $f"
						found=1
				done

				if [ "$found" -eq 0 ]; then
						echo "error: no public key file found in ~/.ssh/"
						rm "$tmp_auth"
						return 1
				fi
		fi

		$env_xcb push "$tmp_auth" /data/app/MAINAPP/.ssh/authorized_keys
		rm "$tmp_auth"
}

paxdump() {
	if [ "$#" -lt 1 ]; then
		echo "[*] usage: paxdump <dump name> [optional: device path to dump]"
		echo "    The resulting dump will be stored in dumps/<dump name>/ inside the working directory"
		return
	fi

	if [ ! -d "$PWD/dumps" ]; then
		mkdir "$PWD/dumps"
		[ "$?" -ne 0 ] && return
	fi

	$env_xcb dump $1 $2
}

paxblink() {
	$env_xcb blink
}

paxscreenshot() {
	$env_xcb framebuffer $1
}

paxsettime() {
	$env_xcb settime $1
}

paxlogcat() {
	$env_xcb logcat $1
}


_AUTOCOMP_CACHE_DIR=''
_AUTOCOMP_CACHE_DATA=''
_AUTOCOMP_CACHE_TIME=-999999
_pax_autocomplete_prepare() {
	local dir prefix line entry mode candidate output now
	
	env_xcb_args="-t 2000"
	now=$SECONDS
	_AUTOCOMP_MATCHES=''

	if [[ "$1" == */* ]]; then
		dir="${1%/*}"
		prefix="${1%/*}/"
		[[ -n "$dir" ]] || dir="/"
	else
		dir="."
		prefix=""
	fi
	
	#2 second TTL for using the cached data
	if [[ "$_AUTOCOMP_CACHE_DIR" == "$dir" ]] && (( 2 > 0 && now - _AUTOCOMP_CACHE_TIME < 2 )); then
		_AUTOCOMP_LISTING="$_AUTOCOMP_CACHE_DATA"
	else #recaching from scratch
		if output="$(paxls "$dir" 2>/dev/null)"; then
			_AUTOCOMP_CACHE_DIR="$dir"
			_AUTOCOMP_CACHE_DATA="$output"
			_AUTOCOMP_CACHE_TIME=$now
			_AUTOCOMP_LISTING="$output"
		else #no data
			_AUTOCOMP_LISTING=''
			return 1
		fi
	fi

	while IFS= read -r line; do
		#continue if line has Perm:
		[[ "$line" == *" Perm: "* ]] || continue

		entry="${line%% Perm: *}"
		mode="${line#* Perm: }"
		mode="${mode%% *}"

		#skip . and .. for obvious reasons
		if [ -z "${1##*/}" ] && { [ "$entry" = "." ] || [ "$entry" = ".." ]; }; then
			continue
		fi

		candidate="${prefix}${entry}"

		#add slash to folders (this is actually broken with symlinks or mounts?)
		[[ "$mode" == 0o4* ]] && candidate+="/"

		_AUTOCOMP_MATCHES+="${candidate}"$'\n'

	done <<< "$_AUTOCOMP_LISTING"

	env_xcb_args=""
	return 0
}

#install autocomplete
if [[ -n "${ZSH_VERSION-}" ]]; then
	if ! whence -w compdef >/dev/null 2>&1; then
		autoload -Uz compinit
		compinit
	fi

	_pax_autocomplete_zsh() {
		local entry label
	
		local -a dir_matches dir_display
		local -a file_matches file_display
	
		#command handler, paxpush does N+1 arguments
		case "${words[1]##*/}" in
			paxls|paxpull)
				(( CURRENT == 2 )) || {
					_files
					return
				}
				;;
		
			paxpush)
				(( CURRENT >= 3 && CURRENT == $#words )) || {
					_files
					return
				}
				;;
		
			*)
				return
				;;
		esac
		
		_pax_autocomplete_prepare "$PREFIX" || return 0
		
		while IFS= read -r entry; do
			[[ -n "$entry" ]] || continue
		
			label="${entry%/}"
			label="${label##*/}"
		
			if [[ "$entry" == */ ]]; then
				dir_matches+=("$entry")
				dir_display+=("${label}/")
			else
				file_matches+=("$entry")
				file_display+=("$label")
			fi
		done <<< "$_AUTOCOMP_MATCHES"
		
		(( $#dir_matches )) && compadd -f -S '' -d dir_display -- "${dir_matches[@]}"
		
		(( $#file_matches )) && compadd -f -d file_display -- "${file_matches[@]}"
	}


	if command -v compdef >/dev/null 2>&1; then
		compdef _pax_autocomplete_zsh paxls paxpull paxpush
		echo "[+] Autocomplete installed for xcb commands on zsh"
	fi
elif command -v complete >/dev/null 2>&1; then #bash

	_pax_autocomplete_bash() {
		local last_word=$((${#COMP_WORDS[@]} - 1))
		local entry has_dirs=0
	
		COMPREPLY=()
	
		case "${COMP_WORDS[0]##*/}" in
			paxls|paxpull)
				(( COMP_CWORD == 1 )) || return 0
				;;
	
			paxpush)
				(( COMP_CWORD >= 2 && COMP_CWORD == last_word )) || return 0
				;;
	
			*)
				return 0
				;;
		esac
	
		_pax_autocomplete_prepare "${COMP_WORDS[COMP_CWORD]}" || return 0
	
		while IFS= read -r entry; do
			[[ -n "$entry" ]] || continue
	
			COMPREPLY+=("$entry")
	
			[[ "$entry" == */ ]] && has_dirs=1
		done <<< "$_AUTOCOMP_MATCHES"
	
		compopt -o filenames 2>/dev/null || :
	
		(( has_dirs )) && compopt -o nospace 2>/dev/null || :
	}

	complete -o default -F _pax_autocomplete_bash paxls paxpull paxpush
	echo "[+] Autocomplete installed for xcb commands on bash"
fi

if [ ! -f $PAXPATH/.xcb_config ]; then
	paxreconfigure
else
	. $PAXPATH/.xcb_config
fi

echo "[+] XCB environment loaded!"