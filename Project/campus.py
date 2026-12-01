"""Generate IOS lab configurations and exercise the campus topology model."""

import argparse
import heapq
from ipaddress import ip_interface, ip_network
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ROUTERS = {"DIST-A": 1, "CORE-1": 2, "CORE-2": 3, "DIST-B": 4}
# Router, port, router, port, IPv4 subnet offset, IPv6 subnet ID, OSPF cost.
LINKS = (
    ("DIST-A", 1, "CORE-1", 1, 0, "f001", 10),
    ("CORE-1", 2, "DIST-B", 1, 4, "f002", 10),
    ("DIST-A", 2, "CORE-2", 1, 8, "f003", 30),
    ("CORE-2", 2, "DIST-B", 2, 12, "f004", 30),
)
# Distribution router, switch, OSPF area, site prefix index, VLANs.
SITES = (
    ("DIST-A", "ACCESS-A", 10, 10, ((10, "ADMIN"), (20, "VOICE"))),
    ("DIST-B", "ACCESS-B", 20, 20, ((30, "STUDENTS"), (40, "SERVERS"))),
)
QOS = """class-map match-any VOICE
 match dscp ef
 exit
class-map match-any VIDEO
 match dscp af41
 exit
policy-map CAMPUS-QUEUES
 class VOICE
  priority percent 20
  exit
 class VIDEO
  bandwidth percent 30
  exit
 exit
policy-map BACKBONE-SHAPER
 class class-default
  shape average 10000000
  service-policy CAMPUS-QUEUES
  exit
 exit
"""


def routed_interface(port, description, address4, mask, address6, area, cost=None):
    commands = [
        f"interface {port}", f" description {description}",
        f" ip address {address4} {mask}", f" ipv6 address {address6}",
        f" ip ospf 10 area {area}", f" ipv6 ospf 10 area {area}",
    ]
    if cost is not None:
        commands += [
            " ip ospf network point-to-point", " ipv6 ospf network point-to-point",
            f" ip ospf cost {cost}", f" ipv6 ospf cost {cost}",
            " service-policy output BACKBONE-SHAPER",
        ]
    return commands + [" no shutdown", " exit"]


def configs():
    result = {}
    for router, number in ROUTERS.items():
        commands = [f"hostname {router}", "ip routing", "ipv6 unicast-routing", QOS.rstrip()]
        ports = []
        for left, left_port, right, right_port, offset, subnet, cost in LINKS:
            if router == left:
                port, peer, host = left_port, right, 1
            elif router == right:
                port, peer, host = right_port, left, 2
            else:
                continue
            name = f"GigabitEthernet{port}"
            ports.append(name)
            commands += routed_interface(
                name, f"To {peer}", f"10.255.0.{offset + host}", "255.255.255.252",
                f"2001:db8:7:{subnet}::{host}/64", 0, cost,
            )

        site4 = []
        site6 = []
        for dist, switch, area, index, vlans in SITES:
            if dist != router:
                continue
            commands += ["interface GigabitEthernet3", f" description Trunk to {switch}",
                         " no shutdown", " exit"]
            for subnet, (vlan, label) in enumerate(vlans, start=1):
                interface = f"GigabitEthernet3.{vlan}"
                vlan_commands = routed_interface(
                    interface, label, f"10.{index}.{subnet}.1", "255.255.255.0",
                    f"2001:db8:7:{index:x}{subnet:02x}::1/64", area,
                )
                vlan_commands.insert(1, f" encapsulation dot1Q {vlan}")
                commands += vlan_commands
            site4.append(f" area {area} range 10.{index}.0.0 255.255.0.0")
            site6.append(f" area {area} range 2001:db8:7:{index:x}00::/56")

        for process, summaries in (("router ospf 10", site4), ("ipv6 router ospf 10", site6)):
            commands += [process, f" router-id 10.255.255.{number}", " passive-interface default"]
            commands += [f" no passive-interface {port}" for port in ports]
            commands += summaries + [" exit"]
        result[router] = "\n".join(commands + ["end", ""])

    for _, switch, _, _, vlans in SITES:
        commands = [f"hostname {switch}"]
        for vlan, label in vlans:
            commands += [f"vlan {vlan}", f" name {label}", " exit"]
        allowed = ",".join(str(vlan) for vlan, _ in vlans)
        # IOSvL2 supports selectable trunk encapsulation.
        commands += ["interface GigabitEthernet0/0", " switchport trunk encapsulation dot1q",
                     " switchport mode trunk", f" switchport trunk allowed vlan {allowed}",
                     " no shutdown", " exit"]
        for port, (vlan, label) in enumerate(vlans, start=1):
            commands += [f"interface GigabitEthernet0/{port}", f" description {label} endpoint",
                         " switchport mode access", f" switchport access vlan {vlan}",
                         " spanning-tree portfast", " no shutdown", " exit"]
        result[switch] = "\n".join(commands + ["end", ""])
    return result


def shortest_path(source, destination, failed=None):
    queue = [(0, (source,))]
    visited = set()
    while queue:
        cost, path = heapq.heappop(queue)
        router = path[-1]
        if router == destination:
            return cost, path
        if router in visited:
            continue
        visited.add(router)
        for left, _, right, _, _, _, metric in LINKS:
            if frozenset((left, right)) == failed:
                continue
            if router in (left, right):
                peer = right if router == left else left
                if peer not in visited:
                    heapq.heappush(queue, (cost + metric, (*path, peer)))
    raise ValueError(f"No route from {source} to {destination}")


def verify():
    prefixes = {4: set(), 6: set()}
    for config in configs().values():
        for line in config.splitlines():
            words = line.split()
            if words[:2] == ["ip", "address"]:
                prefix = ip_interface(f"{words[2]}/{words[3]}").network
            elif words[:2] == ["ipv6", "address"]:
                prefix = ip_interface(words[2]).network
            else:
                continue
            prefixes[prefix.version].add(prefix)
    for family, networks in prefixes.items():
        assert len(networks) == 8, f"Unexpected IPv{family} prefix count"
        assert all(not a.overlaps(b) for a in networks for b in networks if a != b)
    for _, _, _, index, vlans in SITES:
        aggregates = (ip_network(f"10.{index}.0.0/16"),
                      ip_network(f"2001:db8:7:{index:x}00::/56"))
        for aggregate in aggregates:
            assert sum(prefix.subnet_of(aggregate) for prefix in prefixes[aggregate.version]) == len(vlans)
    for source, destination in (("DIST-A", "DIST-B"), ("DIST-B", "DIST-A")):
        assert shortest_path(source, destination) == (20, (source, "CORE-1", destination))
        for left, _, right, _, _, _, _ in LINKS:
            cost, path = shortest_path(source, destination, frozenset((left, right)))
            primary_failed = "CORE-1" in (left, right)
            expected = (60, "CORE-2") if primary_failed else (20, "CORE-1")
            assert (cost, path[1]) == expected
            print(f"{source} to {destination} with {left}–{right} down: {' -> '.join(path)} ({cost})")
    print("PASS: both address plans, site summaries, and all single-link path scenarios.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Regenerate device configurations")
    args = parser.parse_args()
    directory = ROOT / "configs"
    if args.build:
        directory.mkdir(exist_ok=True)
    for device, config in configs().items():
        path = directory / f"{device}.ios"
        if args.build:
            path.write_text(config, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != config:
            parser.exit(1, f"{path.name} is missing or stale. Run python campus.py --build.\n")
    verify()


if __name__ == "__main__":
    main()
