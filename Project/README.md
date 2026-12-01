# Title #7 — Design and Implementation of a Scalable Campus Internetwork

This project connects two campus buildings over a redundant IPv4/IPv6 backbone. Four routers run OSPFv2 for IPv4 and OSPFv3 for IPv6. Each building has an access switch and two VLANs. The backbone uses DSCP-based queuing to prioritize voice and reserve bandwidth for video during congestion.

## Run and deploy

1. Run `python campus.py` to verify the checked-in configuration files, addressing plan, and modeled paths. Run `python campus.py --build` to regenerate the configurations after changing the design.
2. In an isolated Cisco Modeling Labs topology, add four IOS XE routers with the interfaces and QoS features below, two IOSvL2 switches, and four Linux hosts. Use routers such as Catalyst 8000V or CSR 1000v with routed interfaces named `GigabitEthernet1` through `GigabitEthernet3`. Confirm the image accepts hierarchical MQC on the physical routed ports. These files target IOS/IOS XE CLI and require the corresponding device images.
3. Wire the nodes according to the tables. From each clean device console, enter `enable` and `configure terminal`, then paste its file from [configs](configs/). After checking it for command errors, run `copy running-config startup-config`.
4. Configure the hosts with the addresses and gateways below. Complete the [acceptance tests](LAB.md) and record the observed results.

## Topology

```text
                      CORE-1 (preferred)
                      /                \
Host A1 ─ ACCESS-A ─ DIST-A            DIST-B ─ ACCESS-B ─ Host B1
Host A2 ──────┘       \                /            └────── Host B2
                      CORE-2 (backup)
```

### Backbone cabling and addressing

Each row lists the first endpoint followed by the second. The first endpoint uses the first usable IPv4 address and IPv6 host ID `::1`. The second uses the second usable IPv4 address and IPv6 host ID `::2`. All four links are OSPF area 0 with point-to-point network type in both address families.

| First endpoint | Second endpoint | IPv4 subnet | IPv6 subnet | Cost |
| --- | --- | --- | --- | --- |
| DIST-A Gi1 | CORE-1 Gi1 | 10.255.0.0/30 | 2001:db8:7:f001::/64 | 10 |
| CORE-1 Gi2 | DIST-B Gi1 | 10.255.0.4/30 | 2001:db8:7:f002::/64 | 10 |
| DIST-A Gi2 | CORE-2 Gi1 | 10.255.0.8/30 | 2001:db8:7:f003::/64 | 30 |
| CORE-2 Gi2 | DIST-B Gi2 | 10.255.0.12/30 | 2001:db8:7:f004::/64 | 30 |

### Access cabling and host addresses

Connect DIST-A Gi3 to ACCESS-A Gi0/0 and DIST-B Gi3 to ACCESS-B Gi0/0. These links are 802.1Q trunks. Hosts use untagged access ports and static addresses for repeatable testing. Each gateway has host ID `.1` for IPv4 and `::1` for IPv6 in the host's subnet.

| Host | Access port | VLAN | Area | IPv4 host | IPv6 host |
| --- | --- | --- | --- | --- | --- |
| A1 | ACCESS-A Gi0/1 | 10 ADMIN | 10 | 10.10.1.10/24 | 2001:db8:7:a01::10/64 |
| A2 | ACCESS-A Gi0/2 | 20 VOICE | 10 | 10.10.2.10/24 | 2001:db8:7:a02::10/64 |
| B1 | ACCESS-B Gi0/1 | 30 STUDENTS | 20 | 10.20.1.10/24 | 2001:db8:7:1401::10/64 |
| B2 | ACCESS-B Gi0/2 | 40 SERVERS | 20 | 10.20.2.10/24 | 2001:db8:7:1402::10/64 |

For example, on A1, substitute the host's actual interface name for `eth0`:

```bash
sudo ip link set eth0 up
sudo ip address add 10.10.1.10/24 dev eth0
sudo ip route replace default via 10.10.1.1 dev eth0
sudo ip -6 address add 2001:db8:7:a01::10/64 dev eth0
sudo ip -6 route replace default via 2001:db8:7:a01::1 dev eth0
```

## Routing and growth

The distribution routers provide inter-VLAN routing and act as area border routers. OSPF interfaces are passive by default. Only the backbone interfaces form adjacencies. DIST-A summarizes area 10 as `10.10.0.0/16` and `2001:db8:7:a00::/56`. DIST-B summarizes area 20 as `10.20.0.0/16` and `2001:db8:7:1400::/56`. New VLANs can take unused /24 and /64 networks within the corresponding aggregates. A third building can receive its own area, nonoverlapping site blocks, and links to both cores.

The preferred distribution-to-distribution path has backbone cost 20 through CORE-1. Losing either link on that path leaves the cost-60 path through CORE-2. Each building's single distribution router, access switch, and trunk remain local points of failure. IPv6 uses documentation addresses and the lab has no internet uplink.

## Traffic prioritization

Every backbone egress shapes combined IPv4 and IPv6 traffic to 10 Mb/s for repeatable congestion tests. The child policy gives EF traffic strict priority with a configured 20% priority rate, reserves 30% for AF41 video during congestion, and leaves unclassified traffic in the default class. At the configured shaping rate these are nominally 2 Mb/s and 3 Mb/s. Lab endpoints supply the markings. VLAN assignment alone does not set DSCP.

Cisco implementation references. [OSPFv3 and legacy interface syntax](https://www.cisco.com/c/en/us/td/docs/routers/ios/config/17-x/ip-routing/b-ip-routing/m_ip6-route-ospfv3-xe.html), [hierarchical QoS scheduling](https://www.cisco.com/c/en/us/td/docs/routers/ios/config/17-x/qos/b-quality-of-service/m_qos-hierarchical_scheduling.html), [congestion management and LLQ](https://www.cisco.com/c/en/us/td/docs/routers/ios/config/17-x/qos/qos-conmgt-xe-17-book.html).
