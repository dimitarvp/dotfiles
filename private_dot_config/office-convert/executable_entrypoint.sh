#!/bin/sh
# The entry point of the office-convert container. office_convert on the server starts one fresh container per
# call. `convert FORMAT SECONDS [INFILTER]` reads a tar of input files on stdin, converts each file with
# LibreOffice (--convert-to FORMAT) and writes a tar of the results to stdout; messages go to stderr. LibreOffice
# gets SECONDS to finish. INFILTER is the filter LibreOffice opens the inputs with ("HTML (StarWriter)" reads HTML
# as a text document); without it LibreOffice picks one itself. Exit codes: 0 done, 1 bad usage, a tar member
# that points outside the folder or an input filter LibreOffice does not have, 6 a conversion failed or ran out
# of time (stderr names the file).
# `status` prints LibreOffice's version and the cage as the container sees it.
set -eu
in=/work/in
out=/work/out
usage() {
	echo "usage: entrypoint.sh convert FORMAT SECONDS [INFILTER] < in.tar > out.tar | status" >&2
	exit 1
}
case "${1:-}" in
status)
	soffice --version
	echo "user: $(id)"
	if touch /cage-probe 2>/dev/null; then echo "root file system: WRITABLE"; else echo "root file system: read-only"; fi
	echo "network interfaces: $(ls /sys/class/net | tr '\n' ' ')"
	if getent hosts download.documentfoundation.org >/dev/null; then echo "name lookup: WORKS"; else echo "name lookup: fails"; fi
	echo "limits: memory.max $(cat /sys/fs/cgroup/memory.max), cpu.max $(cat /sys/fs/cgroup/cpu.max), pids.max $(cat /sys/fs/cgroup/pids.max)"
	echo "work folder: $(grep ' /work ' /proc/mounts)"
	exit 0
	;;
convert) [ $# -eq 3 ] || [ $# -eq 4 ] || usage ;;
*) usage ;;
esac
format=$2
limit=$3
infilter=${4:-}
ext=${format%%:*}
# LibreOffice ignores an input filter it does not have, without a word, and picks its own
if [ -n "$infilter" ] && ! grep -qF "oor:name=\"$infilter\"" /opt/libreoffice*/share/registry/*.xcd; then
	echo "office_convert: LibreOffice has no input filter named: $infilter" >&2
	exit 1
fi
mkdir "$in" "$out"
cat >/work/in.tar
# the names as stored (-P): without it GNU tar strips a leading / or ../ by itself and carries on
if ! tar -tPf /work/in.tar --warning=no-unknown-keyword >/work/names; then
	echo "office_convert: the input is not a tar" >&2
	exit 1
fi
if grep -qE '^/|(^|/)\.\.(/|$)' /work/names; then
	grep -E '^/|(^|/)\.\.(/|$)' /work/names | sed 's/^/office_convert: tar member points outside the folder: /' >&2
	exit 1
fi
# a result is named after its input without the extension: LibreOffice would write the second of two such
# inputs over the first
dups=$(sed 's#^\./##; s#\.[^./]*$##' /work/names | sort | uniq -d)
if [ -n "$dups" ]; then
	printf '%s\n' "$dups" | sed "s/^/office_convert: two inputs would give one result: /; s/\$/.$ext/" >&2
	exit 1
fi
tar -xf /work/in.tar -C "$in" --no-same-owner --no-same-permissions --warning=no-unknown-keyword
rm /work/in.tar
# plain files at the top of the folder are the only members converted: a link can point anywhere, and two files
# in subfolders could share a result name
if find "$in" -mindepth 1 \( ! -type f -o -path "$in/*/*" \) | grep -q .; then
	find "$in" -mindepth 1 \( ! -type f -o -path "$in/*/*" \) | sed "s#^$in/#office_convert: not a plain file at the top of the tar: #" >&2
	exit 1
fi
set --
for f in "$in"/* "$in"/.[!.]* "$in"/..?*; do
	if [ -e "$f" ]; then set -- "$@" "$f"; fi
done
if [ $# -eq 0 ]; then
	echo "office_convert: the tar holds no files" >&2
	exit 1
fi
rc=0
timeout -k 5 "$limit" soffice -env:UserInstallation=file:///work/profile --headless --norestore \
	${infilter:+"--infilter=$infilter"} --convert-to "$format" --outdir "$out" "$@" >/work/soffice.log 2>&1 || rc=$?
if [ "$rc" -eq 124 ]; then
	for f; do echo "office_convert: ${f##*/}: stopped after the time limit of $limit s" >&2; done
	exit 6
fi
failed=0
for f; do
	b=${f##*/}
	if [ ! -s "$out/${b%.*}.$ext" ]; then
		echo "office_convert: ${b}: conversion failed" >&2
		failed=1
	fi
done
# every file has a result, yet LibreOffice reports a failure: no telling which result to trust
if [ "$failed" -eq 0 ] && [ "$rc" -ne 0 ]; then
	for f; do echo "office_convert: ${f##*/}: conversion failed" >&2; done
	failed=1
fi
if [ "$failed" -eq 1 ]; then
	echo "office_convert: LibreOffice ended with code $rc and said:" >&2
	sed 's/^/  /' /work/soffice.log >&2
	exit 6
fi
cd "$out"
find . -mindepth 1 -print0 | tar -cf - --null --no-recursion -T -
