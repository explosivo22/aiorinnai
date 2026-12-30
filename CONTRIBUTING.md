# Contributing to aiorinnai

Thank you for your interest in contributing to aiorinnai! This document provides guidelines and instructions for contributing.

## Development Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/explosivo22/aiorinnai.git
   cd aiorinnai
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Linux/macOS
   # or
   .venv\Scripts\activate  # Windows
   ```

3. **Install development dependencies and check the environment** (pip >= 25.1)
   ```bash
   pip install --group dev -e .   # venv without pip: uv pip install --python .venv/bin/python --group dev -e .
   scripts/doctor
   ```
   `scripts/doctor` fails with a reason if the Python is below the project floor, cannot run asyncio, or lacks the dev tools that pre-commit and CI call.

4. **Install pre-commit hooks**
   ```bash
   pre-commit install
   ```
   The hooks run the project's own ruff and mypy from the virtualenv, so activate it before committing. It also installs a commit-msg hook that checks the message against the commit conventions; in an older clone, run `pre-commit install` again to get it.

## Development Workflow

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov --cov-report=term-missing

# Run specific test file
pytest tests/test_doctor.py -v
```

### Code Quality

```bash
# Format code
ruff format .

# Lint code
ruff check .

# Auto-fix lint issues
ruff check --fix .

# Type checking
mypy
```

### Pre-commit Hooks

Pre-commit hooks run automatically on `git commit`. To run manually:

```bash
pre-commit run --all-files
```

## Commit Guidelines

We follow [Conventional Commits](https://www.conventionalcommits.org/). Each commit message should be structured as:

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

### Types

- `feat`: A new feature
- `fix`: A bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting, etc.)
- `refactor`: Code refactoring
- `perf`: Performance improvements
- `test`: Adding or updating tests
- `build`: Build system or dependency changes
- `ci`: CI/CD configuration changes
- `chore`: Other maintenance tasks

### Examples

```
feat(device): add support for scheduling

fix(api): correct token refresh timing

docs: update installation instructions

test(user): add tests for get_info method
```

## Pull Request Process

1. Fork the repository and create a feature branch from `main`
2. Make your changes following the coding standards
3. Add or update tests as needed
4. Ensure all tests pass and code quality checks succeed
5. Update documentation if necessary
6. If library users can see the change, add a line under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md) (see CODING_STANDARDS.md §15.3). The commit-msg hook refuses a `feat` or `fix` that changes `aiorinnai/` without one; a fix users cannot see says `Changelog: none` in its body
7. Submit a pull request with a clear description of changes

### Releasing

The maintainer bumps `__version__` in `aiorinnai/__init__.py`. In the same PR, rename `## [Unreleased]` in CHANGELOG.md to `## [X.Y.Z] - YYYY-MM-DD`, add a fresh `## [Unreleased]` above it, and update the compare links at the bottom. Once merged to `main`, the release workflow tags the version, publishes to PyPI and uses that section as the GitHub release notes. If the section is missing, the workflow fails before tagging. Check with `scripts/release-notes X.Y.Z`.

## Code Style

- Follow PEP 8 guidelines (enforced by Ruff)
- Use type hints for all function signatures
- Write docstrings for public functions and classes
- Keep functions focused and concise
- Prefer descriptive variable names

## Questions?

If you have questions, feel free to open an issue for discussion.
