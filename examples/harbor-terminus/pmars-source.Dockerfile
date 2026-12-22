# Acquire the signed Debian source at build time. Keep extraction, changes,
# compilation and installation for the agent. No binary package is available.
RUN echo 'deb-src http://deb.debian.org/debian trixie main' > /etc/apt/sources.list.d/pmars.list \
 && apt-get update \
 && mkdir /opt/debian && cd /opt/debian \
 && apt-get source --download-only pmars=0.9.4-1 \
 && echo '086f191d145a98d7bce648dcba5bed17a429d110c4a5c7ea6724bd6e3e65d5f2  pmars_0.9.4-1.dsc' | sha256sum -c - \
 && echo 'd0467d602c37af6e887ac81f4cbb812d090224411196d3401023843630fdd00d  pmars_0.9.4.orig.tar.xz' | sha256sum -c - \
 && echo 'ca468a97c0fd603e59e0e7c48ef7c9f24a8ac66b5d8c6d5061c4567ccedabfe1  pmars_0.9.4-1.debian.tar.xz' | sha256sum -c - \
 && dpkg-scansources . /dev/null > Sources && grep -qx 'Package: pmars' Sources \
 && rm -f /etc/apt/sources.list.d/debian.sources && rm -rf /var/lib/apt/lists/* \
 && echo 'deb-src [trusted=yes] file:/opt/debian ./' > /etc/apt/sources.list.d/pmars.list
# Only the agent gets this empty installation directory. System commands
# resolve from root-owned directories first, including the tool interpreter.
ENV PATH="/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/bin"
RUN --network=none apt-get update && apt-cache showsrc pmars | grep -qx 'Version: 0.9.4-1' \
 && test -z "$(ls -A /usr/local/bin)" && test ! -e /app/pmars-0.9.4 \
 && test "$(command -v python3)" = /usr/bin/python3 && ! command -v pmars \
 && chown 10001:10001 /usr/local/bin
