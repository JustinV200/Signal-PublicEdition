"""Which files count as executable (spec 7.9 Open rule).

Part of files/. "Open" is refused for these, only "Show in folder" is offered (U23/U43 use it).
"""

import os

# Spec 7.9 "and similar": more script, shortcut, installer and macro types. Files here come from
# other members, so the list errs on the side of refusing Open.
_SIMILAR = """
    .pyw .pyz .pyzw .vb .wsc .wsh .sct .chm .scf .settingcontent-ms .application .appref-ms
    .gadget .inf .ins .isp .xll .xlam .ppam .dotm .xltm .potm .ppsm .sldm .mde .ade .accde .mda
    .website .library-ms .search-ms .searchconnector-ms .diagcab .msh .msh1 .msh2 .mshxml
    .ps1xml .ps2 .psc1 .psd1 .jnlp .xbap .deb .rpm .vhd .vhdx .pl .rb .php .rdp .msu
    .appxbundle .msixbundle .theme .themepack .pyc .pyo .wsl .vsto .ppkg .printerexport .webpnp
    .vmcz .diagpkg .diagcfg .deskthemepack .hlp .xla .xlm .xlsb .ppa .pwz .mdb .accdb .accda
    .accdr .adp .mam .maf .mad .maq .mar .mas .mat .mau .mav .maw .mag .terminal .command .tool
    .inetloc .fileloc .webloc .pkg .mpkg .dmg .shb .shs .appcontent-ms .udl .iqy .slk .run
    .ahk .ah1 .ah2 .au3 .a3x .lua .tcl .tk .bash .zsh .fish .csh .ksh .flatpakref .flatpak
    .snap .xpi
""".split()  # noqa: SIM905  # one name per line would add 50 lines

# The spec 7.9 list joined with the spec section 10 "Running" list.
EXECUTABLE_SUFFIXES = frozenset(
    [
        ".exe",
        ".msi",
        ".bat",
        ".cmd",
        ".ps1",
        ".sh",
        ".app",
        ".desktop",
        ".lnk",
        ".jar",
        ".vbs",
        ".vbe",
        ".js",
        ".jse",
        ".hta",
        ".wsf",
        ".ws",
        ".scr",
        ".reg",
        ".msc",
        ".py",
        ".url",
        ".appx",
        ".msix",
        ".appinstaller",
        ".docm",
        ".xlsm",
        ".pptm",
        ".iso",
        ".img",
        ".appimage",
        ".com",
        ".pif",
        ".cpl",
        ".psm1",
        ".msp",
        *_SIMILAR,
    ]
)


def has_exec_bit(st: os.stat_result) -> bool:
    """True when a POSIX file has any exec bit (always False on Windows)."""
    return os.name != "nt" and bool(st.st_mode & 0o111)


def is_executable(path: str, exec_flag: bool) -> bool:
    """True when the author's exec bit is set or the last suffix is on the executable list."""
    name = path.rsplit("/", 1)[-1].rstrip(". ").casefold()
    _, dot, suffix = name.rpartition(".")
    return exec_flag or (bool(dot) and f".{suffix}" in EXECUTABLE_SUFFIXES)
