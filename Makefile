# Root Makefile — delegates all configuration and targets to tools/make/*.mk.

include tools/make/config.mk
include tools/make/help.mk
include tools/make/setup.mk
include tools/make/quality.mk
include tools/make/test.mk
include tools/make/ci.mk
include tools/make/labs.mk
