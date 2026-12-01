# The doc2structure image: documents (PDF, office files, pictures) as structured data, read by local engines only.
# Built by `doc2structure build` from ~/.config/doc2structure; every `doc2structure convert` or `compare` runs one fresh
# container of it with no network. /app holds the dispatcher (doc2structure.py: the tar in and out, the engines'
# runs, the self-check and the comparison), Python's standard library only. Each engine is a program of its own
# under /opt/engines/<name>/: `run` (the engine contract, see doc2structure.py) and VERSION, with its own Python
# environment beside them when it needs packages.
# The labels let `doc2structure` find a kept result without starting a container: doc2structure.engines lists the
# engines, the first is the default; doc2structure.engine.<name> is that engine's version, the same text as its
# VERSION file. An engine's version must change whenever its output may change, so each pinned program is
# checked during the build and the build stops when it differs from the version written here.
FROM debian:trixie-slim
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 HOME=/work
RUN apt-get update \
	&& apt-get install -y --no-install-recommends python3 poppler-utils \
	&& rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --user-group --home-dir /work --no-create-home --shell /usr/sbin/nologin doc2structure

# the frame: the dispatcher, the assembler, the self-check and the comparison
ARG DOC2STRUCTURE_VERSION=1
COPY doc2structure.py assemble.py check.py compare.py /app/
RUN echo "${DOC2STRUCTURE_VERSION}" >/app/VERSION

# engine textlayer: poppler's pdftotext; its version is its own revision and poppler's
ARG POPPLER_VERSION=25.03.0
ARG TEXTLAYER_REVISION=1
COPY --chmod=0755 engines/textlayer/run /opt/engines/textlayer/run
RUN have=$(pdftotext -v 2>&1 | head -n 1) \
	&& if [ "$have" != "pdftotext version ${POPPLER_VERSION}" ]; then \
		echo "this image has \"$have\": set POPPLER_VERSION to it" >&2; exit 1; fi \
	&& echo "${TEXTLAYER_REVISION}-poppler-${POPPLER_VERSION}" >/opt/engines/textlayer/VERSION

LABEL doc2structure.version="${DOC2STRUCTURE_VERSION}" \
	doc2structure.engines="textlayer" \
	doc2structure.engine.textlayer="${TEXTLAYER_REVISION}-poppler-${POPPLER_VERSION}"
USER doc2structure
WORKDIR /work
ENTRYPOINT ["/usr/bin/python3", "-sE", "/app/doc2structure.py"]
