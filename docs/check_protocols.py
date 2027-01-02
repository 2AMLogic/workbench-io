"""Compare the interface tables with the emulator inventory, without running emulator code."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent
INVENTORY = DOCS / "protocols.txt"
PORTS = DOCS / "ports.md"
TABLE = Path("firmware/examples/protocols/TABLE.md")
LIMIT = 256
COLUMNS = 8
NO_PORT = {"External", "Unsupported"}


def readme_images(text):
    section = text.partition("## Protocols\n")[2].partition("\n## ")[0]
    if not section:
        raise ValueError("README.md: missing Protocols section")
    for line in section.splitlines():
        cells = [s.strip() for s in line.split("|")]
        if len(cells) > 3 and cells[1].isdigit():
            images = re.findall(r"`([\w.-]+\.asm)`", cells[3])
            if not images:
                raise ValueError(f"README.md: missing images in row {cells[1]}")
            for image in images:
                yield cells[1], image
    for image in re.findall(r"`(eth_10bt_\w+\.asm)`", section):
        yield "10BASE-T", image


def library(text):
    for line in text.splitlines():
        if not line.startswith("|") or line.startswith(("| Program |", "|---")):
            continue
        cells = [s.strip() for s in line.strip("|").split("|")]
        match = re.search(r"\[`([\w.-]+)`\]", cells[0])
        if not match or len(cells) != 6 or not cells[4].isdigit():
            raise ValueError(f"{TABLE}: invalid program row: {line}")
        yield "library", match[1], int(cells[4])


def extract(root, refresh):
    readme = (root / "README.md").read_text(encoding="utf-8")
    rows = list(library((root / TABLE).read_text(encoding="utf-8")))
    build = Path("firmware/build")
    images = []
    for group, name in readme_images(readme):
        path = root / build / (name.removesuffix(".asm") + ".hex")
        words = path.read_text(encoding="ascii").splitlines()
        if not all(re.fullmatch("[0-9a-fA-F]{4}", word) for word in words):
            raise ValueError(f"invalid image: {path}")
        images.append((group, name, len(words)))

    def git(*args):
        return subprocess.check_output(["git", "-C", root, *args], text=True).strip()

    if git("rev-parse", "--show-prefix"):
        raise ValueError("--emulator must point to the root of the emulator checkout")
    if refresh and git("status", "--porcelain", "--", "README.md", TABLE, build):
        raise ValueError("refresh requires clean emulator lists and images")
    return git("rev-parse", "HEAD") + "\n" + "".join(f"{group} {key} {words}\n" for group, key, words in images + rows)


def inventory(text):
    commit, _, body = text.partition("\n")
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("expected full emulator commit")
    groups = {str(i) for i in range(1, 17)} | {"10BASE-T", "library"}
    programs = {}
    for line in body.splitlines():
        group, name, words = line.split()
        if name in programs or not words.isdigit() or int(words) < 1:
            raise ValueError(f"duplicate program or invalid length: {line}")
        groups.discard(group)
        programs[name] = int(words)
    if groups:
        raise ValueError(f"missing source lists or README rows: {', '.join(sorted(groups))}")
    for name in ("eth_10bt_p.asm", "eth_10bt_n.asm"):
        if name not in programs:
            raise ValueError(f"missing README transmitter half: {name}")
    return commit, programs


def signal_pins(cell):
    """Expand directed ranges such as →UO0–7, keeping observation pins separate."""
    pins = set()
    for direction, port, first, last in re.findall(r"([→←↔])(UIO|UI|UO)([0-7])(?:–([0-7]))?\b", cell):
        if (port == "UI" and direction != "←") or (port == "UO" and direction != "→"):
            return None
        pins.update(f"{port}{i}" for i in range(int(first), int(last or first) + 1))
    return pins if pins and cell.startswith(f"{len(pins)} ") else None


def ports(text):
    """Port names from the table between one ordered pair of markers in ports.md."""
    begin, end = "<!-- ports:begin -->", "<!-- ports:end -->"
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
        raise ValueError("ports.md: needs one ports:begin marker followed by one ports:end marker")
    body = text.partition(begin)[2].partition(end)[0]
    names = re.findall(r"^\| (`[^|`]+`) \|", body, re.MULTILINE)
    if not names:
        raise ValueError("ports.md: no ports between the markers")
    return [name.strip("`") for name in names]


def check_cards(text, port_names, assignments):
    """Cross-check the design index, including the UART alternative to Header."""
    errors = []
    cards = {name for name in port_names if name.endswith(" card")}
    sheets = {}
    for card, filename in re.findall(r"^\| \[([^]]+)\]\(cards/([a-z0-9-]+\.md)\) \|", text, re.MULTILINE):
        if card not in cards:
            errors.append(f"undefined card: {card}")
        if card in sheets:
            errors.append(f"duplicate card design: {card}")
        sheet = (DOCS / "cards" / filename).read_text(encoding="utf-8")
        if not sheet.startswith(f"# {card} · "):
            errors.append(f"{card}: wrong design sheet {filename}")
        sheets[card] = set(re.findall(r"`([\w.]+)`", sheet))
    errors.extend(f"missing card design: {card}" for card in sorted(cards - sheets.keys()))
    expected = {}
    for name, port in assignments.items():
        if name.startswith("uart_"):
            if port != "Header":
                errors.append(f"{name}: keep Header as primary UART port")
            port = "RS-232 card"
        expected[name] = port
        if port.endswith(" card") and name not in sheets.get(port, set()):
            errors.append(f"{name}: missing from {port} design")
    for card, names in sheets.items():
        for name in sorted(names & expected.keys()):
            if expected[name] != card:
                errors.append(f"{name}: listed on {card} design but assigned to {expected[name]}")
    return errors


def check(text, commit, programs, port_names):
    errors = []
    links = re.findall(r"sg13cmos5l-protocol-emulator/(?:tree|blob)/([\w.-]+)", text)
    if set(links) != {commit}:
        errors.append(f"update the coverage source links to {commit}")
    nets = (DOCS.parent / "hardware/exact_nets.txt").read_text(encoding="utf-8")
    lines = dict(re.findall(r"^(T_\w+): ([^|\n]*)", nets, re.MULTILINE))
    routed = {net[2:] for net, pins in lines.items() if re.match(r"T_U\w+", net) and re.search(r"\bJ[34]\.", pins)}
    # Since #71, UIO2 and UIO3 reach J3 through relay K1: their nets are on the NC contacts (12, 22) and the connector pins on the commons (11, 21)
    for nc, common in (("12", "11"), ("22", "21")):
        via = [net for net, pins in lines.items() if f"K1.{nc}" in pins.split()]
        target = [net for net, pins in lines.items() if f"K1.{common}" in pins.split() and re.search(r"\bJ3\.", pins)]
        if len(via) == 1 and len(target) == 1:
            routed.add(via[0][2:])
    seen = set()
    assignments = {}
    for line in text.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [s.strip() for s in line.strip("|").split("|")]
        name = cells[0].strip("`")
        if name in seen:
            errors.append(f"duplicate coverage: {name}")
        seen.add(name)
        if name not in programs:
            errors.append(f"unknown program: {name}")
        elif len(cells) != COLUMNS or not all(cells[: COLUMNS - 1]):
            errors.append(f"incomplete coverage: {name}")
        elif not cells[COLUMNS - 1]:
            errors.append(f"{name}: no port entry")
        elif cells[COLUMNS - 1] not in port_names + sorted(NO_PORT):
            errors.append(f"{name}: undefined port {cells[COLUMNS - 1]}")
        else:
            assignments[name] = cells[-1]
            words = programs[name]
            expected = str(words) if words <= LIMIT else f"**{words} ×**"
            if cells[1] != expected:
                errors.append(f"{name}: expected {expected} in Words")
            pins = signal_pins(cells[3])
            if not pins:
                errors.append(f"{name}: check line count and directions")
            elif cells[6].startswith("First") and (pins - routed or words > LIMIT):
                errors.append(f"{name}: first-board claim conflicts with header routes or loader limit")
    errors.extend(f"missing coverage: {name}" for name in sorted(programs.keys() - seen))
    errors.extend(check_cards(text, port_names, assignments))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emulator", type=Path, help="also check the source lists in this emulator checkout")
    parser.add_argument("--refresh", action="store_true", help="replace protocols.txt from a clean --emulator")
    parser.add_argument("--coverage", type=Path, default=DOCS / "protocols.md")
    parser.add_argument("--ports", type=Path, default=PORTS, help="port table with ports markers")
    args = parser.parse_args()
    if args.refresh and not args.emulator:
        parser.error("--refresh needs --emulator")
    try:
        source = extract(args.emulator, args.refresh) if args.emulator else INVENTORY.read_text(encoding="ascii")
        commit, programs = inventory(source)
        errors = check(args.coverage.read_text(encoding="utf-8"), commit, programs, ports(args.ports.read_text(encoding="utf-8")))
        if args.refresh:
            INVENTORY.write_text(source, encoding="ascii")
        elif args.emulator and source != INVENTORY.read_text(encoding="ascii"):
            errors.append("emulator checkout differs from protocols.txt (review before --refresh)")
        if errors:
            raise ValueError("\n".join(errors))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
    large = sum(words > LIMIT for words in programs.values())
    print(f"{commit}: {len(programs)} programs covered, {large} over {LIMIT} words")


if __name__ == "__main__":
    main()
