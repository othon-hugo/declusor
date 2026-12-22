# Pull Request

## Summary

<!-- Explain what this PR changes and why. Link related issues below. -->

Closes #

## Type of Change

- [ ] `feat`: New feature, implant, transport, or module
- [ ] `fix`: Bug fix
- [ ] `refactor`: Structural improvement preserving behavior
- [ ] `docs`: Documentation or guide update
- [ ] `test`: Tests, test doubles, or conformance coverage
- [ ] `chore`: Tooling, CI, packaging, or maintenance

## Affected Areas

- [ ] Core (`src/declusor/`, `tests/`)
- [ ] Implants (`plugins/implants/`)
- [ ] Transports (`plugins/transports/`)
- [ ] Documentation (`docs/`, `README.md`)
- [ ] Tooling / CI (`tools/`, `.github/`)
- [ ] Labs (`labs/`)

## Verification

<!-- List the commands you ran to verify your changes. -->

```bash
make check
```

## Pre-Submission Checklist

See [docs/CONTRIBUTING.md](../docs/CONTRIBUTING.md) for full details.

- [ ] `make check` and `make check-invariants` pass with zero errors.
- [ ] Architectural layer boundaries and explicit fail-fast DI invariants are respected.
- [ ] New or modified code has complete type annotations (Mypy strict) and Google-style docstrings.
- [ ] Unit tests follow 1:1 parity (`src/declusor/` ↔ `tests/unit/`) and class-based grouping; no concrete plugin imports in core `tests/`.
- [ ] Any added or modified implant/transport passes its conformance suite (`ImplantConformanceTestSuite` / `TransportConformanceTestSuite`).
- [ ] Relevant documentation (`README.md`, package `README.md` tables, or guides) is updated.
- [ ] Commits follow [Conventional Commits](https://www.conventionalcommits.org/).
