# Campus lab acceptance tests

Save console output and iperf3 results for each test. The expected outcomes below are acceptance criteria. Live IOS execution is required to record actual forwarding, convergence time, and QoS performance.

| Test | Expected result | Observed result |
| --- | --- | --- |
| VLANs and trunks | Each access port is in its assigned VLAN and each trunk permits both local VLANs | Pending live lab |
| OSPFv2 and OSPFv3 | Two FULL backbone neighbors on each router in both protocols | Pending live lab |
| Route summarization | The remote site's aggregates appear as inter-area routes in both address families | Pending live lab |
| Host reachability | Same-site and cross-site pings pass in both address families | Pending live lab |
| Failover and recovery | Both address families resume through CORE-2, then return to CORE-1 after restoration | Pending live lab |
| QoS | EF, AF41, and default counters grow on the congested egress in both IPv4 and IPv6 trials | Pending live lab |

## 1. Check VLANs, OSPF, and forwarding

On each switch run `show vlan brief` and `show interfaces trunk`. On each router run:

```text
show ip interface brief
show ipv6 interface brief
show ip ospf neighbor
show ipv6 ospf neighbor
show ip route ospf
show ipv6 route ospf
```

On DIST-A, expect inter-area routes to `10.20.0.0/16` and `2001:db8:7:1400::/56` through Gi1. On DIST-B check the corresponding area 10 summaries through Gi1. IPv6 OSPF routes typically show a link-local next-hop address.

From A1, ping A2 at `10.10.2.10` and `2001:db8:7:a02::10`, then ping B2 at `10.20.2.10` and `2001:db8:7:1402::10`. Repeat the cross-site pings from B2 to A1 to verify the return direction independently.

## 2. Fail a backbone link

Start continuous IPv4 and IPv6 pings from A1 to B2 in separate terminals using `ping -D -i 1`. On DIST-A, enter interface configuration for `GigabitEthernet1` and issue `shutdown`. Check that both routing tables now use Gi2 and that replies resume. Record the interval between the last successful reply before failure and the first successful reply after failure. Restore with `no shutdown` and verify that both routing tables select Gi1 again.

Repeat for CORE-1 Gi2 and for each CORE-2 backbone link, restoring each interface before the next trial. A CORE-2 link failure should leave the preferred path via CORE-1 in place.

## 3. Demonstrate traffic prioritization

Use iperf3 on A1 and B2. Open three B2 terminals and run one process per port:

```bash
iperf3 -s -p 5201
iperf3 -s -p 5202
iperf3 -s -p 5203
```

Start the following A1 flows within a few seconds of one another. The offered rate totals 18 Mb/s against the 10 Mb/s backbone shaper. The IP traffic-class bytes below correspond to DSCP 0, AF41 (34), and EF (46).

```bash
iperf3 -4 -c 10.20.2.10 -p 5201 -u -b 12M -t 45 -S 0x00
iperf3 -4 -c 10.20.2.10 -p 5202 -u -b 5M -t 40 -S 0x88
iperf3 -4 -c 10.20.2.10 -p 5203 -u -b 1M -t 35 -S 0xb8
```

Capture `show policy-map interface GigabitEthernet1 output` on DIST-A before and during the run and after it completes. Check that the three streams increment their corresponding child-class counters, that the shaped link is congested, and that unclassified traffic still forwards. Record receiver throughput, jitter, and loss for each flow. Repeat with the 1 Mb/s stream marked `0x00` to compare its loss and jitter without priority, keeping the other streams and rates fixed. Capture receiver output across multiple trials if the difference is small. Repeat both trials using `-6 -c 2001:db8:7:1402::10`. For a backup-path test, shut DIST-A Gi1, confirm failover, and read the counters on Gi2.
