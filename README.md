# Zelixins

Zelixins is the graphical installer for ZelixOS. It uses Archinstall for the base system installation, then applies the selected ZelixOS applications, desktop settings, and appearance components. The interface is written in Python and PyQt6.

![Latest Zelixins welcome screen in the ZelixOS live desktop](docs/images/zelixins.png)

The installer interface supports English, Turkish, and Spanish. The installed system locale is selected separately from all UTF-8 locales available in the live system's glibc data.

## Before you install

- Boot the ZelixOS live ISO and connect to the internet. Installation packages are downloaded from configured Arch and Zelix repositories.
- Back up files from every disk you might select. Erase mode wipes the selected disk; replace and manual modes format only the partitions marked in the preview.
- The target disk must have at least 25 GiB. The installer shows a proposed partition layout before installation.
- Manual mode opens GParted for creating or resizing partitions, then assigns their mount points in the installer. Disk encryption is not available.
- When testing, use a virtual machine first. Check the firmware mode, selected bootloader, desktop session, and reboot behavior.

## Installation walkthrough

The installer has ten screens. Use **Back** and **Next** to move between setup screens; the summary screen is the last point to review choices before disk changes begin.

### 1. Welcome and installer language

Choose English, Türkçe, or Español in the language selector, then start the installation flow. This changes the installer interface only. You select the language for the installed system on the next screen.

### 2. System and regional settings

Set the installed system locale, keyboard layout, and time zone. The locale list is searchable, displays codes such as `tr_TR.UTF-8`, and includes the UTF-8 locales supplied by glibc on the live system. Choose one or more kernels: Stable Linux, LTS, Zen, or Hardened. Select the bootloader that matches the machine's firmware. UEFI offers systemd-boot, GRUB, rEFInd, and Limine. BIOS offers only GRUB; incompatible choices are disabled and checked again before installation. The current BIOS disk layout uses an Ext4 `/boot` partition, while Archinstall requires a FAT boot partition for Limine.

### 3. Installation type and appearance

Choose a starting profile. **Minimal** installs the selected desktop and its essential packages; **Standard** adds Zelix Hello, Updater, CLI, Firefox, Dolphin, Konsole, Fastfetch, and compatible Aurora themes; **Full Experience** adds common multimedia, office, graphics, development, Flatpak, Paru, and wallpaper packages. **Custom** lets you choose individual applications and appearance components. Editing a preset switches it to Custom.

Appearance components can include the desktop theme, wallpaper collection, SDDM theme, Plymouth boot splash, and GRUB theme. Some options depend on the selected login manager or bootloader, so incompatible choices are disabled.

### 4. Desktop sessions and login manager

Select one or more sessions: KDE Plasma, GNOME, Xfce, Hyprland, Sway, i3, or bspwm. If you select multiple desktops, each appears as a session at the login screen. Choose a login manager supported by every selected desktop. The installer filters incompatible combinations and checks the choice before moving on.

Available desktop previews are in [`previews/`](previews/README.md): [KDE Plasma](previews/kde-plasma.png), [GNOME](previews/gnome.png), [Xfce](previews/xfce.png), [Hyprland](previews/hyprland.png), [Sway](previews/sway.png), [i3](previews/i3.png), and [bspwm](previews/bspwm.png).

| KDE Plasma | GNOME |
| --- | --- |
| ![KDE Plasma preview](previews/kde-plasma.png) | ![GNOME preview](previews/gnome.png) |

### 5. Package mirror regions

Select one or more regions near you to provide package download mirrors. The worldwide mirror is selected by default. A working network connection is required; slow or unreachable mirrors can make package installation take longer or fail.

### 6. Target disk and partition layout

Refresh the disk list if a drive is missing, then select the target disk and one of three methods:

- **Erase the disk:** Create a new FAT32 `/boot` on UEFI (Ext4 on BIOS), a root partition, and optionally a separate `/home`. Choose root and home filesystems and the root size. This erases the whole disk.
- **Replace a partition:** Choose an existing system partition and a suitable boot partition. The system partition is formatted; the boot partition and other partitions are kept.
- **Manual partitioning:** Use GParted to create or resize partitions, refresh the disk list, then assign distinct `/`, `/boot`, and optional `/home` partitions. Root is formatted. Boot and home are kept unless you explicitly select formatting for them.

The plan lists each partition action before installation. An existing UEFI boot partition must be a FAT32 ESP; BIOS needs an Ext4 boot partition. Selected partitions must be unmounted, root needs at least 20 GiB, and the boot partition must have enough space for the selected kernels. Btrfs can use Zstandard compression. Zram is selected here and does not create an on-disk swap partition. Disk encryption is not available.

> **Destructive operation:** Confirm the disk, partition paths, and Format/Keep actions in the preview and final summary. GParted applies its own partition changes before the installer continues.

### 7. Root password and user accounts

You can set and confirm a root password. If you leave it blank, add at least one administrator. Add at least one regular user; the installer requires a user for a desktop login. Confirm the user's password and choose whether that account receives administrator (`sudo`) privileges. Administrator access is enabled by default. User names must be lowercase and may contain numbers, `_`, or `-`.

### 8. Applications and optional packages

Review the packages selected by the installation profile, search the catalogue, and add or remove optional packages. Depending on the item, the source may be an Arch repository, ZelixRepo, Flatpak, or AUR. You can also enter a package name from an enabled Arch repository. Steam requires multilib, which the installer enables when needed. Essential packages for the selected desktop are retained.

### 9. Installation summary

Review the target disk and generated layout, locale, zram, desktop sessions, login manager, keyboard, time zone, mirror regions, kernels, bootloader, users, and selected applications. The checks below the summary verify connectivity, disk size, firmware/bootloader compatibility, and selected Arch repository packages. Refresh them after changing your network or mirror setup. The checks run again before installation. Go back to change a choice. The **Start Installation** action asks you to confirm the destructive disk operation.

## Branding configuration

Edit [`config/branding.json`](config/branding.json) to set the displayed distro name, window title, installed hostname, image paths, and UI colors. Image paths are relative to the installer directory; for example, set `images.logo` to `icons/my-logo.png` and place that file there. `images.previews`, `images.backgrounds`, and `images.theme_previews` select image directories. The `colors` object maps current six-digit hex colors to replacements; changing a value updates all matching installer styles. Restart the installer after editing the config. Package recipes must include the `config` directory and any new images.

The branding file controls the installer UI and hostname. Zelix-specific package profiles, application names, and post-install assets still need separate changes for another distribution.

### 10. Installation progress and first boot

Keep the computer powered on and wait while the installer displays Archinstall and post-install output. Do not close the installer or power off while work is in progress. If an error appears, save the visible output for troubleshooting. After a success message, restart, remove the installation media when prompted, and sign in with the user account you created.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| No target disk appears | Refresh the list; check that the VM or firmware exposes a disk and that storage is not hidden behind an unsupported controller. |
| The disk layout is rejected | Check that the target is at least 25 GiB and that the selected filesystem and separate-home sizes fit. |
| Package downloads fail | Check live-session networking and the selected mirror regions, then retry with reachable mirrors. |
| No compatible login manager is available | Change the selected desktop sessions or choose a login manager supported by all of them. |
| The installed system does not boot | Check whether the machine booted in UEFI or BIOS mode and whether the selected bootloader matches it. Review the install log and test the same configuration in a VM. |
| A selected application is unavailable | Confirm that the required repository is enabled and the live session has internet access. Custom package names are checked against enabled Arch repositories. |

## Run from source

The installer is intended to run in the ZelixOS live session, where Archinstall, package tools, filesystem utilities, and the ZelixOS payload are available:

```bash
zelix-installer
```

For interface development, install Python, PyQt6, Qt translations and image formats, then launch it from the source directory:

```bash
python myself.py
```

The source-only launch does not provide a complete installation environment. Disk and install operations require the live-session tools and administrator privileges.

## Project layout

| Path | Purpose |
| --- | --- |
| `myself.py` | Main window, navigation, translations, and install flow |
| `desktop_page.py`, `installation_type_page.py` | Desktop/login-manager and profile selections |
| `disk_page.py`, `disk_layout.py` | Disk selection, generated partition plan, and validation |
| `installer_support.py`, `system_locale.py` | System helpers and installed locale configuration |
| `zelix_post_install.sh` | Post-install configuration |
| `zelixdeps/` | Optional desktop, login, boot, and wallpaper assets |
| `previews/`, `backgrounds/`, `icons/` | Installer preview and interface assets |

The package recipe and stable package index are maintained in [ZelixRepo](https://github.com/ZelixOS/zelix-repo/tree/main/zelixins).

## Contributing

Bug reports and changes should include the installer version, live ISO version, firmware mode, selected desktop/login manager, filesystem and disk size, the steps to reproduce, and relevant installation output. Remove passwords and personal data from logs. Test disk changes in a virtual machine before using physical hardware.
