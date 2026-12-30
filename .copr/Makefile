spec ?= $(CURDIR)/tern.spec
outdir ?= $(CURDIR)/dist

.PHONY: srpm
srpm:
	@# COPR binds both checkout and result directory under /mnt inside Mock.
	@if [ "$$(id -u)" = 0 ] && [ -d /builddir ]; then \
	  case "$(CURDIR):$(outdir)" in /mnt/*:/mnt/*) \
	    dnf -y install python3 git-core openssl gnupg2 tar gzip xz zstd rpm-build patch findutils ;; \
	  esac; \
	fi
	./scripts/make-srpm.sh "$(spec)" "$(outdir)"
