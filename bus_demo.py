"""Simulate confirmed RS-485 and Classical CAN transmissions."""
import argparse
from dataclasses import dataclass


@dataclass(frozen=True)
class CanFrame:
    identifier: int
    data: bytes
    extended: bool = False

    def __post_init__(self):
        maximum = 0x1FFFFFFF if self.extended else 0x7FF
        if not 0 <= self.identifier <= maximum:
            raise ValueError("CAN identifier out of range")
        if len(self.data) > 8:
            raise ValueError("Classical CAN payload is limited to 8 bytes")

    def __str__(self):
        kind = "extended" if self.extended else "standard"
        return f"{kind} ID=0x{self.identifier:X} DATA={self.data.hex(' ')}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    protocols = parser.add_subparsers(dest="protocol", required=True)
    rs485 = protocols.add_parser("rs485")
    can = protocols.add_parser("can")
    for command in (rs485, can):
        command.add_argument("data", help="Hex payload, for example '01 02'")
    can.add_argument("--id", type=lambda value: int(value, 0), required=True)
    can.add_argument("--extended", action="store_true")
    args = parser.parse_args()
    try:
        data = bytes.fromhex(args.data)
        if args.protocol == "can":
            preview = str(CanFrame(args.id, data, args.extended))
        else:
            if not data:
                raise ValueError("RS-485 payload must contain at least one byte")
            preview = data.hex(" ")
    except ValueError as error:
        parser.error(str(error))

    print(f"SIM {args.protocol.upper()} TX preview: {preview}")
    if input("Type SEND to confirm on this terminal: ") != "SEND":
        print("Cancelled")
        return
    print(f"SIM TX: {preview}")
    print(f"SIM LOOPBACK RX: {preview}")


if __name__ == "__main__":
    main()
