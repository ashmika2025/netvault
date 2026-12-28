FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    frr \
    openssh-server \
    sudo \
    iproute2 \
    iputils-ping \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Create dedicated network automation user (disables direct root SSH login)
RUN useradd -m -s /bin/bash -G frr,frrvty netadmin \
    && echo "netadmin:NetVault@2026" | chpasswd \
    && echo "netadmin ALL=(root) NOPASSWD: /usr/bin/vtysh" > /etc/sudoers.d/netadmin \
    && chmod 0440 /etc/sudoers.d/netadmin

# Local-lab SSH config (password auth enabled for initial lab setup)
RUN mkdir -p /etc/ssh/sshd_config.d \
    && printf "PermitRootLogin no\nPasswordAuthentication yes\n" > /etc/ssh/sshd_config.d/netvault.conf

COPY restore_config.sh /usr/local/bin/netvault-restore
RUN sed -i 's/\r$//' /usr/local/bin/netvault-restore \
    && chmod 755 /usr/local/bin/netvault-restore \
    && echo "netadmin ALL=(root) NOPASSWD: /usr/local/bin/netvault-restore" > /etc/sudoers.d/netadmin-restore \
    && chmod 0440 /etc/sudoers.d/netadmin-restore
        
COPY entrypoint.sh /entrypoint.sh
RUN sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh

EXPOSE 22

CMD ["/entrypoint.sh"]