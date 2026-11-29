# The office converter image: LibreOffice from The Document Foundation's own Linux packages, checked against
# the SHA-256 that their download page publishes, with the free fonts built to the widths of Microsoft's
# (Liberation for Times New Roman, Arial and Courier New, Carlito for Calibri, Caladea for Cambria) and DejaVu.
# Built on the server by `office_convert build`. Every call runs a fresh container of it, so every call gets a
# LibreOffice profile of its own. Another release: its version, and the SHA-256 from the tarball's
# .mirrorlist page under https://download.documentfoundation.org/libreoffice/stable/
ARG LO_VERSION=26.8.3
ARG LO_SHA256=e7cd3538e85818ff9dd9bb65386769fde927011242aace5a144989f4000dcabf

# the download stage: the tarball and its unpacked packages never reach the final image's layers
FROM debian:stable-slim AS fetch
ARG LO_VERSION
ARG LO_SHA256
RUN apt-get update \
	&& apt-get install -y --no-install-recommends ca-certificates curl \
	&& curl -fsSL -o /lo.tar.gz \
		"https://download.documentfoundation.org/libreoffice/stable/${LO_VERSION}/deb/x86_64/LibreOffice_${LO_VERSION}_Linux_x86-64_deb.tar.gz" \
	&& echo "${LO_SHA256}  /lo.tar.gz" | sha256sum -c - \
	&& mkdir /lo \
	&& tar -xzf /lo.tar.gz -C /lo --strip-components 1

FROM debian:stable-slim
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 HOME=/work
RUN apt-get update \
	&& apt-get install -y --no-install-recommends \
		fontconfig fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea fonts-dejavu-core \
		libcairo2 libcups2t64 libdbus-1-3 libglib2.0-0t64 libnss3 libsm6 libx11-xcb1 libxinerama1 \
	&& rm -rf /var/lib/apt/lists/*
RUN --mount=type=bind,from=fetch,source=/lo/DEBS,target=/debs dpkg -i /debs/*.deb \
	&& ln -s /opt/libreoffice*/program/soffice /usr/local/bin/soffice
RUN useradd --uid 10001 --user-group --home-dir /work --no-create-home --shell /usr/sbin/nologin office
COPY --chmod=0755 entrypoint.sh /app/entrypoint.sh
USER office
WORKDIR /work
ENTRYPOINT ["/app/entrypoint.sh"]
