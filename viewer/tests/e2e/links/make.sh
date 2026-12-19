#!/bin/sh
# Make links.pdf and shifted.pdf from links.tex, in an isolated environment (an empty HOME and TeX trees, no TEXINPUTS), so they depend on nothing of this machine but TeX Live.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp "$here/links.tex" "$work/"
cd "$work"
tex() {
	for run in 1 2; do
		env -i PATH="$PATH" HOME="$work/home" TEXMFHOME="$work/tm" TEXMFLOCAL="$work/tm" TEXMFVAR="$work/tv" TEXMFCONFIG="$work/tc" SOURCE_DATE_EPOCH=0 FORCE_SOURCE_DATE=1 \
			pdflatex -interaction=nonstopmode -halt-on-error -jobname="$1" "$2" >/dev/null
	done
	cp "$1.pdf" "$here/"
}
tex links '\input{links}'
tex shifted '\def\shifted{}\input{links}'
