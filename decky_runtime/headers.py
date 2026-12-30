"""Tells from a file's first bytes which processor a compiled program is made for."""


def made_for(data):
    """Its format and processor, such as ("ELF", "aarch64"); None when it is no such program."""
    if data.startswith(b"\x7fELF"):
        if len(data) < 20 or data[4] not in (1, 2) or data[5] not in (1, 2) or data[6] != 1:
            return "ELF", "unknown"
        order = "little" if data[5] == 1 else "big"
        size, position = (64, 52) if data[4] == 2 else (52, 40)
        if (
            len(data) < size
            or int.from_bytes(data[20:24], order) != 1
            or int.from_bytes(data[position : position + 2], order) != size
            or int.from_bytes(data[16:18], order) not in (1, 2, 3, 4)
        ):
            return "ELF", "unknown"
        machine = int.from_bytes(data[18:20], order)
        if machine in (183, 62) and data[4] != 2 or machine in (3, 40) and data[4] != 1:
            return "ELF", "unknown"
        return "ELF", {183: "aarch64", 62: "x86_64", 3: "x86", 40: "arm"}.get(machine, "unknown")
    if data.startswith(b"MZ"):
        return "PE", "unknown"
    if data[:4] in (
        b"\xcf\xfa\xed\xfe",
        b"\xce\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf",
        b"\xfe\xed\xfa\xce",
        b"\xca\xfe\xba\xbe",
        b"\xbe\xba\xfe\xca",
    ):
        if data[:4] in (b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca"):
            return "Mach-O", "unknown"
        size = 32 if data[:4] in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf") else 28
        if len(data) < size:
            return "Mach-O", "unknown"
        order = "little" if data[:4] in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe") else "big"
        cpu = int.from_bytes(data[4:8], order) if len(data) >= 8 else 0
        if bool(cpu & 0x1000000) != (size == 32):
            return "Mach-O", "unknown"
        return "Mach-O", {0x100000C: "aarch64", 0x1000007: "x86_64"}.get(cpu, "unknown")
    return None
