#!/usr/bin/env bash
# board9_setup.sh — prepare a FRESH Raspberry Pi OS install on a Raspberry Pi 3 B
# for the main board 9 (KiCad v2) breadboard pin tests, and put it back afterward.
# Run it ON the Pi:
#
#     sudo bash ~/board9/board9_setup.sh            # set up, then reboot
#     sudo bash ~/board9/board9_setup.sh --check    # show what is set, change nothing
#     sudo bash ~/board9/board9_setup.sh --restore  # back to the fresh OS, then reboot
#
# It assumes a fresh OS: nothing from the Colorimeter app or from older main
# boards (cal8, board 8) is installed. If it finds any sign of them, it stops and
# says what it found, and changes nothing.
#
# What setup does (each step prints what it did):
#   1. Checks that the OS is fresh (see above).
#   2. Installs the apt packages the bench program needs. They are the same
#      libraries the Colorimeter app uses (provisioning/deploy/bootstrap_system.sh
#      installs them too): lgpio, spidev, smbus2, plus i2c-tools and alsa-utils.
#      No pip, no venv, no RPi.GPIO, no pigpio.
#   3. Saves the original /boot/firmware/config.txt and cmdline.txt (once).
#   4. Adds the board 9 block at the end of config.txt (replaces an older block).
#   5. Takes the serial console out of cmdline.txt (GPIO14 is the amp's SD pin).
#   6. Loads the i2c-dev kernel module at every boot, through its own file
#      /etc/modules-load.d/board9.conf. Without it the touch bus has no
#      /dev/i2c-3. (raspi-config does this when it turns I2C on; a fresh OS
#      does not.)
#
# What --restore does:
#   Copies the original config.txt and cmdline.txt back, checks that they match,
#   deletes the backup folder and /etc/modules-load.d/board9.conf. The packages stay installed, because the
#   Colorimeter app installs the same ones. After the reboot the OS is as it was
#   before setup, ready for the Colorimeter install.
#
# Pin plan: edocs/pcb_specs/main_board_9_guide_2_pin_list.md (KiCad v2, 2026-12-14).
# Safe to run twice.

set -euo pipefail

# BOARD9_ROOT is for trying the script on a desktop copy only: it prefixes every
# path and skips apt, systemctl and the root check. Leave it unset on the Pi.
ROOT="${BOARD9_ROOT:-}"
CONFIG="$ROOT/boot/firmware/config.txt"
CMDLINE="$ROOT/boot/firmware/cmdline.txt"
BACKUP_DIR="$ROOT/boot/firmware/board9_backup"   # holds the original files
MODULES_FILE="$ROOT/etc/modules-load.d/board9.conf"  # loads i2c-dev at boot
MARK_BEGIN="# >>> main board 9 bench test >>>"
MARK_END="# <<< main board 9 bench test <<<"
PKGS=(python3-lgpio python3-spidev python3-smbus2 i2c-tools alsa-utils)

# Signs that this is not a fresh OS: Colorimeter app services and files.
APP_UNITS=(colorimeter.service colorimeter-gpio-init.service)
APP_PATHS=(/home/mgwwg/Colorimeter /etc/systemd/system/colorimeter.service
           /etc/systemd/system/colorimeter-gpio-init.service)

# Active config.txt lines that would take a board 9 pin. A fresh OS has none of
# them (its examples are commented out with "#"). If one is active, setup stops.
CLASH_PATTERNS=(
    'dtparam=i2c_arm=on'          # hardware I2C would take GPIO2 (backlight) and GPIO3 (button)
    'dtparam=i2c=on'
    'dtparam=i2s=on'
    'dtoverlay=spi0-1cs'          # would free CE1, which board 9 needs as the 595 latch
    'dtoverlay=spi1-'             # SPI1 would take GPIO16 to GPIO21
    'dtoverlay=w1-gpio'
    'dtoverlay=gpio-led'
    'dtoverlay=i2c-gpio'
    'dtoverlay=max98357a'
    'dtoverlay=gpio-shutdown'
    'dtoverlay=gpio-poweroff'     # would stop GPIO3 waking the Pi
    'dtoverlay=gpio-key'
    'dtoverlay=pwm'
    'enable_uart='
    'gpio='
)

BLOCK=$(cat <<'EOF'
# >>> main board 9 bench test >>>
[all]
# Written by provisioning/bench/board9_setup.sh. Pin plan: KiCad v2, 2026-12-14.
# Remove with: sudo bash ~/board9/board9_setup.sh --restore
# "Pi-Pin" = header position. The numbers below are GPIO numbers.
#
# SPI0: display on CE0 (GPIO8, Pi-Pin 24), 595 latch on CE1 (GPIO7, Pi-Pin 26)
dtparam=spi=on
# Hardware I2C off: frees GPIO2 (Pi-Pin 3, backlight) and GPIO3 (Pi-Pin 5, power button)
dtparam=i2c_arm=off
# Touch: software I2C bus 3 -> /dev/i2c-3. SDA = GPIO13 (Pi-Pin 33), SCL = GPIO26 (Pi-Pin 37)
dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=13,i2c_gpio_scl=26,i2c_gpio_delay_us=2
# 1-Wire on GPIO17 (Pi-Pin 11). The default would be GPIO4, the touch interrupt.
dtoverlay=w1-gpio,gpiopin=17
# Power LED on GPIO5 (Pi-Pin 29), lit as soon as the kernel starts
dtoverlay=gpio-led,gpio=5,label=panel_led,trigger=default-on
# Amp: I2S on GPIO18, 19, 21 (Pi-Pins 12, 35, 40). SD (mute) on GPIO14 (Pi-Pin 8).
# sdmode-pin is required: the default is GPIO4, the touch interrupt.
dtoverlay=max98357a,sdmode-pin=14
# Buttons 1 and 2: input with pull-up from early boot (reset default is pull-down)
gpio=22,27=ip,pu
# Serial port off: GPIO14 is the amp SD pin, GPIO15 is spare
enable_uart=0
# Not used on purpose: gpio-shutdown, gpio-key, gpio-poweroff
# <<< main board 9 bench test <<<
EOF
)

need_root() {
    if [[ -z "$ROOT" && $EUID -ne 0 ]]; then
        echo "Run with sudo:  sudo bash $0 $*" >&2
        exit 1
    fi
}

# Print config.txt without the board 9 block, so its own lines are not counted.
config_outside_block() {
    sed "/$MARK_BEGIN/,/$MARK_END/d" "$CONFIG"
}

# Print every sign that this is not a fresh OS. Prints nothing on a fresh OS.
not_fresh_signs() {
    local pat
    for pat in "${CLASH_PATTERNS[@]}"; do
        config_outside_block | grep -nE "^[[:space:]]*${pat}" \
            | sed "s|^|  config.txt line |" || true
    done
    [[ -z "$ROOT" ]] || return 0
    local u p
    for u in "${APP_UNITS[@]}"; do
        if systemctl list-unit-files "$u" 2>/dev/null | grep -q "^$u"; then
            echo "  installed service: $u"
        fi
    done
    for p in "${APP_PATHS[@]}"; do
        [[ -e "$p" ]] && echo "  found: $p"
    done
    return 0
}

show_state() {
    echo "── Board 9 lines now active in $CONFIG ──"
    sed -n "/$MARK_BEGIN/,/$MARK_END/p" "$CONFIG" | grep -vE '^\s*#' || echo "  (no board 9 block)"
    echo "── Other lines that would take a board 9 pin, or Colorimeter app files ──"
    local signs
    signs=$(not_fresh_signs)
    if [[ -n "$signs" ]]; then echo "$signs"; else echo "  (none)"; fi
    echo "── Serial console in $CMDLINE ──"
    if grep -qE 'console=(serial0|ttyAMA0|ttyS0)' "$CMDLINE"; then
        echo "  ON (board 9 needs it off)"
    else
        echo "  off"
    fi
    echo "── i2c-dev module at boot ──"
    if [[ -f "$MODULES_FILE" ]]; then echo "  on ($MODULES_FILE)"; else echo "  off (no /dev/i2c-3)"; fi
    echo "── Backup of the original files ──"
    if [[ -f "$BACKUP_DIR/config.txt" ]]; then echo "  $BACKUP_DIR"; else echo "  (none)"; fi
    [[ -z "$ROOT" ]] || return 0
    echo "── Packages ──"
    for p in "${PKGS[@]}"; do
        if dpkg -s "$p" >/dev/null 2>&1; then echo "  ok       $p"; else echo "  MISSING  $p"; fi
    done
}

do_restore() {
    need_root "$@"
    if [[ ! -f "$BACKUP_DIR/config.txt" || ! -f "$BACKUP_DIR/cmdline.txt" ]]; then
        echo "No backup in $BACKUP_DIR. Nothing to restore." >&2
        exit 1
    fi
    cp "$BACKUP_DIR/config.txt" "$CONFIG"
    cp "$BACKUP_DIR/cmdline.txt" "$CMDLINE"
    if cmp -s "$BACKUP_DIR/config.txt" "$CONFIG" && cmp -s "$BACKUP_DIR/cmdline.txt" "$CMDLINE"; then
        rm -rf "$BACKUP_DIR"
        echo "Restored the original $CONFIG and $CMDLINE, and deleted $BACKUP_DIR"
    else
        echo "The copied files do not match the backup. Backup kept in $BACKUP_DIR" >&2
        exit 1
    fi
    rm -f "$MODULES_FILE"
    echo "Deleted $MODULES_FILE (i2c-dev no longer loaded at boot)"
    if grep -q "$MARK_BEGIN" "$CONFIG"; then
        echo "WARNING: the board 9 block is still in $CONFIG" >&2
        exit 1
    fi
    echo "The packages stay installed (the Colorimeter app uses the same ones)."
    echo "Reboot to use the original settings:  sudo reboot"
}

do_setup() {
    need_root "$@"

    echo "== 1. Check that the OS is fresh =="
    local signs
    signs=$(not_fresh_signs)
    if [[ -n "$signs" ]]; then
        echo "This does not look like a fresh OS. Found:" >&2
        echo "$signs" >&2
        echo "Nothing was changed. Use a fresh Raspberry Pi OS install, or remove these" >&2
        echo "by hand and run this again." >&2
        exit 1
    fi
    echo "  ok: no clashing config.txt lines, no Colorimeter app files"

    echo "== 2. Packages =="
    if [[ -z "$ROOT" ]]; then
        apt-get update
        apt-get install -y "${PKGS[@]}"
    fi

    echo "== 3. Backups =="
    mkdir -p "$BACKUP_DIR"
    if [[ -f "$BACKUP_DIR/config.txt" ]]; then
        echo "  Keeping the existing original backup in $BACKUP_DIR"
    else
        cp "$CONFIG" "$BACKUP_DIR/config.txt"
        cp "$CMDLINE" "$BACKUP_DIR/cmdline.txt"
        echo "  Saved the original config.txt and cmdline.txt in $BACKUP_DIR"
    fi

    echo "== 4. Add the board 9 block =="
    sed -i "/$MARK_BEGIN/,/$MARK_END/d" "$CONFIG"          # drop an older block
    sed -i -e :a -e '/^\n*$/{$d;N;ba' -e '}' "$CONFIG"   # drop blank lines at the end
    printf '\n%s\n' "$BLOCK" >> "$CONFIG"
    echo "  Added at the end of $CONFIG"

    echo "== 5. Serial console off =="
    if grep -qE 'console=(serial0|ttyAMA0|ttyS0),[0-9]+ ?' "$CMDLINE"; then
        sed -i -E 's/console=(serial0|ttyAMA0|ttyS0),[0-9]+ ?//' "$CMDLINE"
        echo "  Removed the serial console from $CMDLINE"
    else
        echo "  Already off"
    fi

    echo "== 6. Load i2c-dev at boot =="
    mkdir -p "$(dirname "$MODULES_FILE")"
    printf '# Written by board9_setup.sh: gives the touch bus its /dev/i2c-3.\ni2c-dev\n' > "$MODULES_FILE"
    echo "  Wrote $MODULES_FILE"
    if [[ -z "$ROOT" ]]; then
        modprobe i2c-dev && echo "  Loaded i2c-dev now too"
    fi

    echo
    show_state
    echo
    echo "Done. Now reboot:  sudo reboot"
}

case "${1:-}" in
    --check)   show_state ;;
    --restore) do_restore "$@" ;;
    "")        do_setup "$@" ;;
    *)         echo "Usage: sudo bash $0 [--check | --restore]" >&2; exit 2 ;;
esac
