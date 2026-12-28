#!/bin/bash
set -e

ROUTER_HOSTNAME="${ROUTER_HOSTNAME:-r1-core}"
ROUTER_ID="${ROUTER_ID:-10.255.255.1}"

# Enable FRR daemons needed for lab routing
sed -i 's/^zebra=.*/zebra=yes/' /etc/frr/daemons
sed -i 's/^ospfd=.*/ospfd=yes/' /etc/frr/daemons
sed -i 's/^staticd=.*/staticd=yes/' /etc/frr/daemons

# Ensure integrated vtysh config mode
grep -q "^service integrated-vtysh-config" /etc/frr/vtysh.conf 2>/dev/null || echo "service integrated-vtysh-config" >> /etc/frr/vtysh.conf

# Seed initial FRR config only on first start
if [ ! -f /etc/frr/.netvault_seeded ]; then
    cat <<EOF > /etc/frr/frr.conf
frr defaults traditional
hostname ${ROUTER_HOSTNAME}
log syslog informational
no ipv6 forwarding
!
interface lo
 ip address ${ROUTER_ID}/32
!
router ospf
 ospf router-id ${ROUTER_ID}
 network 10.255.255.0/24 area 0
 network 172.30.0.0/24 area 0
!
line vty
!
EOF
    touch /etc/frr/.netvault_seeded
fi

chown -R frr:frr /etc/frr
chown frr:frrvty /etc/frr/vtysh.conf
chmod 640 /etc/frr/frr.conf /etc/frr/daemons /etc/frr/vtysh.conf

# Start FRRouting daemons
/usr/lib/frr/frrinit.sh start

# Generate SSH host keys and run SSHD in foreground
ssh-keygen -A
mkdir -p /run/sshd
exec /usr/sbin/sshd -D -e